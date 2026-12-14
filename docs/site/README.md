# Maintain the product documentation

Documentation source is `content.mjs`, grouped into user workflows, administration,
and developer reference. Each page has a stable slug, an optional app module,
a description, searchable keywords and sections. Use the existing paragraph,
steps, table, note, diagram, code and related-guide blocks. Keep instructions
grounded in implemented UI labels and API contracts. State permission,
configuration, evidence and side-effect limits explicitly.

Run from the repository root:

```sh
node scripts/build-docs.mjs --with-mermaid
```

This generates static HTML at public/docs/index.html and
public/docs/guides/<slug>/index.html and a local section search index.
The build validates unique page/section IDs and every contextual link in
public/js/docs-links.js. Generated pages are not versioned; Docker builds
them automatically. Keep the original Crowther tokens, fonts and mark
unchanged. The optional Mermaid bundle is retrieved as an exact-version
npm tarball at build time, without running dependency lifecycle scripts.
No browser CDN, external search or model is used by the docs. Diagrams render
only repository-authored text in strict mode; source remains readable if
the renderer is unavailable. Run a text-only build by omitting --with-mermaid.

For a new module, add the guide, map the module in docs-links.js and map
specific complex card headings to section anchors. Preserve existing slugs
and section IDs or update every link together. Every guide can link back
to its app module using the allowlisted module parameter. The API reference
loads the running /openapi.json schema and never sends live operation requests.

Use `python serve_frontend.py` for local preview. The documentation CI job
checks all static article and contextual links, keyboard search, mobile and
dark modes, Mermaid rendering, live API schema, app-to-guide and guide-to-app
navigation. Screenshots are stored as CI artifacts. Review them before release.
