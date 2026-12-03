1. Validate a receipt from a supplier into a retail warehouse of a zone,
   from the back office or from the point of sale.
2. When the shelf price of the zone no longer keeps the minimum markup,
   the validation is refused with a message naming the price change
   request sent to the zone manager, who gets an activity. The request is
   reachable from the *Price change request* button of the receipt and
   from *Inventory > Operations > Price Change Requests*.
3. The zone manager (or an inventory administrator) reviews the lines,
   may raise the approved price, and clicks *Apply*. A zone manager or an
   inventory administrator validating the receipt himself applies the
   request on the spot.
4. The applied prices are written as fixed prices on the zone pricelist,
   and a draft retail price change document (Proces Verbal) is opened for
   every shop of the zone that holds the product.
5. Validate the receipt again.

When an approval rule (for instance from an approval module) guards the
*Apply* button of the request, it decides who may apply: the *Zone
Manager* field of the request can be used as its approver, and the
receipt applies the request by itself once the approval is given.
