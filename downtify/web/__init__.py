"""The HTTP layer: the FastAPI app and everything tied to a request.

- :mod:`downtify.web.app` - ``build_app``: start-up and shutdown,
  middleware, the routers and the static mounts.
- :mod:`downtify.web.routers` - every router, in the order the app
  includes them.
- :mod:`downtify.web.routes` - the routers, one module per area; the
  package docstring lists the endpoints the web app relies on.
- :mod:`downtify.web.deps` / :mod:`downtify.web.admin_access` - request
  dependencies: who is asking, admin checks, the library-only guard.
- :mod:`downtify.web.static` - the SPA build and the library audio mount.
- :mod:`downtify.web.etag` - ``ETag`` / ``304`` for JSON answers.
- :mod:`downtify.web.json_rows` - long lists of library rows as JSON.

No business rules live here: a route parses the request, calls a
service or a domain package and shapes the answer.
"""
