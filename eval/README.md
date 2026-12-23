# Golden set: real sold prices to test Snag's pricing against

`golden.csv` holds items whose real sold price is known. `make eval-pricing LIVE=1` prices each one on eBay the
way Snag would today and reports how far off it is, for the live rule and two alternatives. A pricing change goes
in only if it brings those numbers down.

One row per sold item:

| column | what |
|---|---|
| title | the listing title, as written |
| brand | the brand, as in a Snag search (`Carhartt`, `Ralph Lauren`) |
| category | `tops`, `bottoms`, `outerwear`, `shoes` or `accessories` |
| sold_price | what it actually sold for, in dollars (the item, not shipping) |
| sold_on | date it sold (YYYY-MM-DD) |
| source | where the price came from: `my sales`, `ebay sold`, `poshmark sold` |

Best sources:
1. **The reseller's own sales.** eBay Seller Hub → Orders → Download report gives a CSV with titles and sale
   prices; Poshmark → My Sales shows each sale. These are exactly the brands and items Snag is hunting.
2. **eBay sold listings**, looked up by hand: search the item on ebay.com, tick *Sold items* in the filters.

50 rows across the searches is plenty to start. Keep it to real sales: never estimates.
