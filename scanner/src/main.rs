//! smell-scan: walk a directory of Rust sources, parse every file with `syn`,
//! and count Rust-specific code smells in non-test code.
//!
//! Usage: smell-scan <root> [--top N] [--match-arms N] [--if-let-depth N]
//!                          [--god-fields N] [--impl-lines N] [--lifetimes N]
//!
//! Prints one JSON document to stdout: totals, per-file counts and the worst
//! offenders for each smell.

use proc_macro2::Span;
use serde::Serialize;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use syn::spanned::Spanned;
use syn::visit::{self, Visit};
use walkdir::WalkDir;

#[derive(Clone, Copy)]
struct Thresholds {
    match_arms: usize,
    if_let_depth: usize,
    god_fields: usize,
    impl_lines: usize,
    lifetimes: usize,
    nesting: usize,
}

#[derive(Default, Serialize, Clone)]
struct Counts {
    files: u64,
    code_lines: u64,
    clone_calls: u64,
    unwrap_calls: u64,
    expect_calls: u64,
    rc_refcell: u64,
    arc_mutex: u64,
    arc_rwlock: u64,
    matches: u64,
    huge_matches: u64,
    max_match_arms: u64,
    deep_if_let: u64,
    max_if_let_depth: u64,
    structs: u64,
    god_structs: u64,
    max_struct_fields: u64,
    impls: u64,
    big_impls: u64,
    max_impl_lines: u64,
    items: u64,
    pub_items: u64,
    fields: u64,
    pub_fields: u64,
    lifetime_soup_types: u64,
    max_type_lifetimes: u64,
    unsafe_blocks: u64,
    unsafe_blocks_undocumented: u64,
    unsafe_fns: u64,
    unsafe_fns_undocumented: u64,
    unsafe_impls: u64,
    deep_nesting_fns: u64,
    max_nesting: u64,
}

impl Counts {
    fn add(&mut self, o: &Counts) {
        macro_rules! sum { ($($f:ident),*) => { $( self.$f += o.$f; )* } }
        macro_rules! max { ($($f:ident),*) => { $( self.$f = self.$f.max(o.$f); )* } }
        sum!(files, code_lines, clone_calls, unwrap_calls, expect_calls, rc_refcell, arc_mutex,
             arc_rwlock, matches, huge_matches, deep_if_let, structs, god_structs, impls,
             big_impls, items, pub_items, fields, pub_fields, lifetime_soup_types,
             unsafe_blocks, unsafe_blocks_undocumented, unsafe_fns, unsafe_fns_undocumented,
             unsafe_impls, deep_nesting_fns);
        max!(max_match_arms, max_if_let_depth, max_struct_fields, max_impl_lines,
             max_type_lifetimes, max_nesting);
    }
}

#[derive(Serialize, Clone)]
struct Offender {
    file: String,
    line: usize,
    name: String,
    value: u64,
}

struct FileVisitor<'a> {
    file: String,
    lines: &'a [&'a str],
    th: Thresholds,
    c: Counts,
    offenders: BTreeMap<&'static str, Vec<Offender>>,
    if_let_depth: usize,
    nesting: usize,
    fn_max_nesting: usize,
    item_name: Vec<String>,
}

fn line_of(span: Span) -> usize {
    span.start().line
}

fn is_test_attr(attrs: &[syn::Attribute]) -> bool {
    attrs.iter().any(|a| {
        let p = a.path();
        if p.is_ident("test") || p.segments.last().is_some_and(|s| s.ident == "test") {
            return true;
        }
        if p.is_ident("cfg") {
            let toks = a.meta.to_token_stream_string();
            // cfg(test), cfg(all(test, ..)) but not cfg(not(test))
            return toks.contains("test") && !toks.contains("not (test)") && !toks.contains("not(test)");
        }
        false
    })
}

trait MetaStr {
    fn to_token_stream_string(&self) -> String;
}
impl MetaStr for syn::Meta {
    fn to_token_stream_string(&self) -> String {
        quote::ToTokens::to_token_stream(self).to_string()
    }
}

fn doc_mentions_safety(attrs: &[syn::Attribute]) -> bool {
    attrs.iter().any(|a| {
        a.path().is_ident("doc") && a.meta.to_token_stream_string().to_lowercase().contains("safety")
    })
}

fn is_pub(v: &syn::Visibility) -> bool {
    matches!(v, syn::Visibility::Public(_))
}

/// Last path segment ident + first generic type argument, e.g. `Rc<RefCell<T>>` -> ("Rc", Some(RefCell<T>)).
fn outer_and_inner(tp: &syn::TypePath) -> Option<(String, Option<&syn::Type>)> {
    let seg = tp.path.segments.last()?;
    let inner = match &seg.arguments {
        syn::PathArguments::AngleBracketed(ab) => ab.args.iter().find_map(|a| match a {
            syn::GenericArgument::Type(t) => Some(t),
            _ => None,
        }),
        _ => None,
    };
    Some((seg.ident.to_string(), inner))
}

fn type_last_ident(t: &syn::Type) -> Option<String> {
    match t {
        syn::Type::Path(tp) => tp.path.segments.last().map(|s| s.ident.to_string()),
        _ => None,
    }
}

impl<'a> FileVisitor<'a> {
    fn offend(&mut self, kind: &'static str, span: Span, value: u64) {
        let name = self.item_name.last().cloned().unwrap_or_default();
        self.offenders.entry(kind).or_default().push(Offender {
            file: self.file.clone(),
            line: line_of(span),
            name,
            value,
        });
    }

    /// Is there a `SAFETY:` comment on the line of `span` or within the 3 lines above it?
    fn has_safety_comment(&self, span: Span) -> bool {
        let line = line_of(span); // 1-based
        if line == 0 {
            return false;
        }
        let lo = line.saturating_sub(4);
        let hi = line.min(self.lines.len());
        self.lines[lo..hi].iter().any(|l| l.to_lowercase().contains("safety"))
    }

    fn lifetimes_of(&mut self, g: &syn::Generics, span: Span, name: &str) {
        let n = g.lifetimes().count() as u64;
        self.c.max_type_lifetimes = self.c.max_type_lifetimes.max(n);
        if n as usize >= self.th.lifetimes {
            self.c.lifetime_soup_types += 1;
            self.item_name.push(name.to_string());
            self.offend("lifetime_soup", span, n);
            self.item_name.pop();
        }
    }

    fn enter_fn(&mut self) -> (usize, usize, usize) {
        let saved = (self.if_let_depth, self.nesting, self.fn_max_nesting);
        self.if_let_depth = 0;
        self.nesting = 0;
        self.fn_max_nesting = 0;
        saved
    }

    fn exit_fn(&mut self, saved: (usize, usize, usize), span: Span) {
        let depth = self.fn_max_nesting as u64;
        self.c.max_nesting = self.c.max_nesting.max(depth);
        if self.fn_max_nesting > self.th.nesting {
            self.c.deep_nesting_fns += 1;
            self.offend("deep_nesting", span, depth);
        }
        (self.if_let_depth, self.nesting, self.fn_max_nesting) = saved;
    }

    fn nest<F: FnOnce(&mut Self)>(&mut self, f: F) {
        self.nesting += 1;
        self.fn_max_nesting = self.fn_max_nesting.max(self.nesting);
        f(self);
        self.nesting -= 1;
    }

    fn count_item_vis(&mut self, v: &syn::Visibility) {
        self.c.items += 1;
        if is_pub(v) {
            self.c.pub_items += 1;
        }
    }
}

impl<'ast, 'a> Visit<'ast> for FileVisitor<'a> {
    fn visit_item_mod(&mut self, m: &'ast syn::ItemMod) {
        if is_test_attr(&m.attrs) {
            return;
        }
        self.count_item_vis(&m.vis);
        visit::visit_item_mod(self, m);
    }

    fn visit_item_fn(&mut self, f: &'ast syn::ItemFn) {
        if is_test_attr(&f.attrs) {
            return;
        }
        self.count_item_vis(&f.vis);
        if f.sig.unsafety.is_some() {
            self.c.unsafe_fns += 1;
            if !doc_mentions_safety(&f.attrs) {
                self.c.unsafe_fns_undocumented += 1;
            }
        }
        self.item_name.push(f.sig.ident.to_string());
        let saved = self.enter_fn();
        visit::visit_item_fn(self, f);
        self.exit_fn(saved, f.sig.ident.span());
        self.item_name.pop();
    }

    fn visit_impl_item_fn(&mut self, f: &'ast syn::ImplItemFn) {
        if is_test_attr(&f.attrs) {
            return;
        }
        // Visibility of inherent methods is counted in visit_item_impl.
        if f.sig.unsafety.is_some() {
            self.c.unsafe_fns += 1;
            if !doc_mentions_safety(&f.attrs) {
                self.c.unsafe_fns_undocumented += 1;
            }
        }
        self.item_name.push(f.sig.ident.to_string());
        let saved = self.enter_fn();
        visit::visit_impl_item_fn(self, f);
        self.exit_fn(saved, f.sig.ident.span());
        self.item_name.pop();
    }

    fn visit_item_impl(&mut self, i: &'ast syn::ItemImpl) {
        if is_test_attr(&i.attrs) {
            return;
        }
        self.c.impls += 1;
        let span = i.span();
        let lines = (span.end().line.saturating_sub(span.start().line) + 1) as u64;
        self.c.max_impl_lines = self.c.max_impl_lines.max(lines);
        let self_name = quote::ToTokens::to_token_stream(&i.self_ty).to_string();
        if lines as usize > self.th.impl_lines {
            self.c.big_impls += 1;
            self.item_name.push(self_name.clone());
            self.offend("big_impls", span, lines);
            self.item_name.pop();
        }
        if i.unsafety.is_some() {
            self.c.unsafe_impls += 1;
        }
        // Inherent impls: count method visibility toward the pub ratio.
        if i.trait_.is_none() {
            for it in &i.items {
                if let syn::ImplItem::Fn(f) = it {
                    if !is_test_attr(&f.attrs) {
                        self.count_item_vis(&f.vis);
                    }
                }
            }
        }
        self.lifetimes_of(&i.generics, span, &self_name);
        self.item_name.push(self_name);
        visit::visit_item_impl(self, i);
        self.item_name.pop();
    }

    fn visit_item_struct(&mut self, s: &'ast syn::ItemStruct) {
        if is_test_attr(&s.attrs) {
            return;
        }
        self.count_item_vis(&s.vis);
        self.c.structs += 1;
        let n = s.fields.len() as u64;
        for f in &s.fields {
            self.c.fields += 1;
            if is_pub(&f.vis) {
                self.c.pub_fields += 1;
            }
        }
        self.c.max_struct_fields = self.c.max_struct_fields.max(n);
        let name = s.ident.to_string();
        if n as usize >= self.th.god_fields {
            self.c.god_structs += 1;
            self.item_name.push(name.clone());
            self.offend("god_structs", s.span(), n);
            self.item_name.pop();
        }
        self.lifetimes_of(&s.generics, s.span(), &name);
        visit::visit_item_struct(self, s);
    }

    fn visit_item_enum(&mut self, e: &'ast syn::ItemEnum) {
        if is_test_attr(&e.attrs) {
            return;
        }
        self.count_item_vis(&e.vis);
        self.lifetimes_of(&e.generics, e.span(), &e.ident.to_string());
        visit::visit_item_enum(self, e);
    }

    fn visit_item_union(&mut self, u: &'ast syn::ItemUnion) {
        self.count_item_vis(&u.vis);
        self.lifetimes_of(&u.generics, u.span(), &u.ident.to_string());
        visit::visit_item_union(self, u);
    }

    fn visit_item_type(&mut self, t: &'ast syn::ItemType) {
        self.count_item_vis(&t.vis);
        self.lifetimes_of(&t.generics, t.span(), &t.ident.to_string());
        visit::visit_item_type(self, t);
    }

    fn visit_item_trait(&mut self, t: &'ast syn::ItemTrait) {
        if is_test_attr(&t.attrs) {
            return;
        }
        self.count_item_vis(&t.vis);
        visit::visit_item_trait(self, t);
    }

    fn visit_item_const(&mut self, c: &'ast syn::ItemConst) {
        self.count_item_vis(&c.vis);
        visit::visit_item_const(self, c);
    }

    fn visit_item_static(&mut self, s: &'ast syn::ItemStatic) {
        self.count_item_vis(&s.vis);
        visit::visit_item_static(self, s);
    }

    fn visit_expr_method_call(&mut self, m: &'ast syn::ExprMethodCall) {
        let name = m.method.to_string();
        match (name.as_str(), m.args.len()) {
            ("clone", 0) => self.c.clone_calls += 1,
            ("unwrap", 0) => {
                self.c.unwrap_calls += 1;
                self.offend("unwrap", m.method.span(), 1);
            }
            ("expect", 1) => self.c.expect_calls += 1,
            _ => {}
        }
        visit::visit_expr_method_call(self, m);
    }

    fn visit_type_path(&mut self, tp: &'ast syn::TypePath) {
        if let Some((outer, Some(inner))) = outer_and_inner(tp) {
            let inner = type_last_ident(inner).unwrap_or_default();
            match (outer.as_str(), inner.as_str()) {
                ("Rc", "RefCell") => self.c.rc_refcell += 1,
                ("Arc", "Mutex") => self.c.arc_mutex += 1,
                ("Arc", "RwLock") => self.c.arc_rwlock += 1,
                _ => {}
            }
        }
        visit::visit_type_path(self, tp);
    }

    fn visit_expr_match(&mut self, m: &'ast syn::ExprMatch) {
        self.c.matches += 1;
        let arms = m.arms.len() as u64;
        self.c.max_match_arms = self.c.max_match_arms.max(arms);
        if arms as usize > self.th.match_arms {
            self.c.huge_matches += 1;
            self.offend("huge_matches", m.match_token.span, arms);
        }
        self.visit_expr(&m.expr);
        self.nest(|v| {
            for arm in &m.arms {
                v.visit_arm(arm);
            }
        });
    }

    fn visit_expr_for_loop(&mut self, e: &'ast syn::ExprForLoop) {
        self.visit_expr(&e.expr);
        self.nest(|v| v.visit_block(&e.body));
    }

    fn visit_expr_while(&mut self, e: &'ast syn::ExprWhile) {
        self.visit_expr(&e.cond);
        self.nest(|v| v.visit_block(&e.body));
    }

    fn visit_expr_loop(&mut self, e: &'ast syn::ExprLoop) {
        self.nest(|v| v.visit_block(&e.body));
    }

    fn visit_expr_closure(&mut self, e: &'ast syn::ExprClosure) {
        self.nest(|v| v.visit_expr(&e.body));
    }

    fn visit_expr_if(&mut self, e: &'ast syn::ExprIf) {
        let is_let = matches!(*e.cond, syn::Expr::Let(_));
        if is_let {
            self.if_let_depth += 1;
            let d = self.if_let_depth as u64;
            self.c.max_if_let_depth = self.c.max_if_let_depth.max(d);
            // Count only the point where the threshold is first crossed, so one deep
            // pyramid counts once rather than once per extra level.
            if self.if_let_depth == self.th.if_let_depth + 1 {
                self.c.deep_if_let += 1;
                self.offend("deep_if_let", e.if_token.span, d);
            }
        }
        // Condition is not nested inside the `if let`; the branches are.
        self.visit_expr(&e.cond);
        self.nest(|v| v.visit_block(&e.then_branch));
        if is_let {
            self.if_let_depth -= 1;
        }
        if let Some((_, els)) = &e.else_branch {
            if matches!(**els, syn::Expr::If(_)) {
                self.visit_expr(els); // `else if` stays at the same depth
            } else {
                self.nest(|v| v.visit_expr(els));
            }
        }
    }

    fn visit_expr_unsafe(&mut self, u: &'ast syn::ExprUnsafe) {
        self.c.unsafe_blocks += 1;
        if !self.has_safety_comment(u.unsafe_token.span) {
            self.c.unsafe_blocks_undocumented += 1;
            self.offend("undocumented_unsafe", u.unsafe_token.span, 1);
        }
        visit::visit_expr_unsafe(self, u);
    }
}

fn skip_dir(rel: &Path) -> bool {
    let Some(name) = rel.file_name().and_then(|n| n.to_str()) else { return false };
    // `target` is cargo's build dir unless it's a module inside src/ (e.g. cc-rs src/target/)
    if name == "target" {
        return !rel.parent().is_some_and(|p| p.components().any(|c| c.as_os_str() == "src"));
    }
    matches!(name, ".git" | "tests" | "benches" | "examples" | "fuzz" | "testdata" | "test-data")
        || name.starts_with('.')
}

fn main() {
    let mut args = std::env::args().skip(1);
    let mut root: Option<PathBuf> = None;
    let mut top = 15usize;
    let mut th = Thresholds { match_arms: 20, if_let_depth: 3, god_fields: 15, impl_lines: 500, lifetimes: 3, nesting: 4 };
    while let Some(a) = args.next() {
        let mut num = |name: &str| -> usize {
            args.next().and_then(|v| v.parse().ok()).unwrap_or_else(|| {
                eprintln!("{name} needs a number");
                std::process::exit(2)
            })
        };
        match a.as_str() {
            "--top" => top = num("--top"),
            "--match-arms" => th.match_arms = num("--match-arms"),
            "--if-let-depth" => th.if_let_depth = num("--if-let-depth"),
            "--god-fields" => th.god_fields = num("--god-fields"),
            "--impl-lines" => th.impl_lines = num("--impl-lines"),
            "--lifetimes" => th.lifetimes = num("--lifetimes"),
            "--nesting" => th.nesting = num("--nesting"),
            "-h" | "--help" => {
                eprintln!("usage: smell-scan <root> [--top N] [--match-arms N] [--if-let-depth N] [--god-fields N] [--impl-lines N] [--lifetimes N] [--nesting N]");
                return;
            }
            _ => root = Some(PathBuf::from(a)),
        }
    }
    let root = root.unwrap_or_else(|| PathBuf::from("."));

    let mut totals = Counts::default();
    let mut per_file: BTreeMap<String, Counts> = BTreeMap::new();
    let mut offenders: BTreeMap<&'static str, Vec<Offender>> = BTreeMap::new();
    let mut parse_errors: Vec<String> = Vec::new();

    let walker = WalkDir::new(&root)
        .into_iter()
        .filter_entry(|e| e.depth() == 0 || !skip_dir(e.path().strip_prefix(&root).unwrap_or(e.path())));
    for entry in walker.filter_map(Result::ok) {
        let p = entry.path();
        if !entry.file_type().is_file() || p.extension().and_then(|e| e.to_str()) != Some("rs") {
            continue;
        }
        let rel = p.strip_prefix(&root).unwrap_or(p).to_string_lossy().into_owned();
        // build scripts are not product code
        if p.file_name().is_some_and(|n| n == "build.rs") {
            continue;
        }
        let Ok(src) = std::fs::read_to_string(p) else { continue };
        let ast = match syn::parse_file(&src) {
            Ok(a) => a,
            Err(_) => {
                parse_errors.push(rel);
                continue;
            }
        };
        let lines: Vec<&str> = src.lines().collect();
        let mut v = FileVisitor {
            file: rel.clone(),
            lines: &lines,
            th,
            c: Counts::default(),
            offenders: BTreeMap::new(),
            if_let_depth: 0,
            nesting: 0,
            fn_max_nesting: 0,
            item_name: Vec::new(),
        };
        // file-level #![cfg(test)]
        if !is_test_attr(&ast.attrs) {
            v.visit_file(&ast);
        }
        v.c.files = 1;
        v.c.code_lines = lines.iter().filter(|l| {
            let t = l.trim();
            !t.is_empty() && !t.starts_with("//")
        }).count() as u64;
        totals.add(&v.c);
        for (k, mut o) in v.offenders {
            offenders.entry(k).or_default().append(&mut o);
        }
        per_file.insert(rel, v.c);
    }

    // Keep only the worst `top` offenders per smell; unwraps are aggregated per file+fn.
    let mut top_offenders: BTreeMap<&'static str, Vec<Offender>> = BTreeMap::new();
    for (k, mut v) in offenders {
        if k == "unwrap" {
            let mut agg: BTreeMap<(String, String), (usize, u64)> = BTreeMap::new();
            for o in v {
                let e = agg.entry((o.file, o.name)).or_insert((o.line, 0));
                e.1 += 1;
            }
            v = agg.into_iter().map(|((file, name), (line, value))| Offender { file, line, name, value }).collect();
        }
        v.sort_by(|a, b| b.value.cmp(&a.value).then(a.file.cmp(&b.file)).then(a.line.cmp(&b.line)));
        v.truncate(top);
        top_offenders.insert(k, v);
    }

    let out = serde_json::json!({
        "root": root.to_string_lossy(),
        "thresholds": {
            "match_arms": th.match_arms, "if_let_depth": th.if_let_depth,
            "god_fields": th.god_fields, "impl_lines": th.impl_lines, "lifetimes": th.lifetimes,
            "nesting": th.nesting,
        },
        "totals": totals,
        "per_file": per_file,
        "top": top_offenders,
        "parse_errors": parse_errors,
    });
    println!("{}", serde_json::to_string(&out).expect("serialize"));
}
