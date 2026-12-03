# Matching a focus to routes

The focus is plain words ("product pages and the cart") or URL patterns (`/shop/*`). Read
`$W/route-map.md`: its table lists each route's pattern, role (`product`, `listing`, `cart`, `article`,
`contact`, `home`…), URL count and examples.

- **Words:** match them against the role first, then the pattern and the examples. "Product pages" is
  the routes with role `product`; "the cart" is role `cart`, or a pattern with `cart` or `basket`.
- **Patterns:** `/shop/*` keeps every route whose pattern starts with `/shop/`.
- **Both together:** a route is kept when any part of the focus matches it.
- **Equally good matches:** two routes that both fit one part of the focus, and you can't tell which
  one the user means (`/blog/{slug}` and `/news/{slug}` for "articles"). Ask; don't pick.
- **Partial map:** when the summary starts with "Partial map", tell the user that some routes may be
  missing, and continue.

`samples.py` gives one URL per layout (the map's templates), not per route: two routes built on the
same layout give one page, and a route with two layouts gives two. That is what keeps the board short.

Say which routes you kept, in one line each, when you report the result.
