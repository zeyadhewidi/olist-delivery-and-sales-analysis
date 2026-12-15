# Olist delivery analysis

## Executive summary

Olist gives customers a delivery date about twelve days later than it needs, and still misses it
on 6.77% of orders. The misses are not spread evenly: Rio de Janeiro runs at 12.1% late while Sao
Paulo runs at 4.5%, and a seller who hands a parcel to the carrier after the ship-by date is
almost four times as likely to end up late.

Three findings, in order of how much a marketplace can act on them:

1. **The promise is the problem, not the speed.** 79% of orders arrive more than a week before the
   date the customer was given, and the average promise is 24.4 days against an actual 12.5. One
   flat date across a country this size is why the Northeast runs at 12.7% late while Sao Paulo
   sits on two weeks of unused buffer.
2. **Seller handover is the one lever a marketplace controls directly.** Orders handed to the
   carrier after the ship-by date arrive late 20.80% of the time, against 5.38% when handed over
   on time, and those 8,723 orders are 27.8% of all late orders.
3. **Lateness is a review-score problem.** Orders 1-3 days late still average 3.29 out of 5, but
   at 4-7 days the average is 2.10 and two thirds of them get 1-2 stars. 62.4% of all late orders
   end at 1-2 stars.

What I would do: make the promise depend on the route, track seller handover as its own number,
and treat lateness as a review-score problem with a delivery cause. The detail, the checks that
did not work, and the limits of this data are below.

It runs on the public Olist dataset: 96,470 delivered orders, September 2016 to August 2018.

## The numbers

| | |
|---|---|
| Delivered orders analysed | 96,470 of 99,441 |
| Late, meaning a later day than promised | 6,534 (6.77%) |
| Median result against the promise | 12 days early |
| Average promise / average actual delivery | 24.4 days / 12.5 days |
| Average review score, on time vs late | 4.29 vs 2.27 |
| Goods plus freight, delivered orders only | R$15.42M over 96,470 orders |
| Freight as a share of goods value | 16.66%, R$22.83 per order |
| Customers who ordered a second time | 3.0% of 93,350 |

| Factor | Late rate |
|---|---|
| Seller handed over after the ship-by date (8,723 orders) | 20.80% |
| Seller handed over on time (87,746 orders) | 5.38% |
| Seller in another state (61,895 orders) | 8.03% |
| Seller in the same state (34,575 orders) | 4.52% |
| Promised in 7 days or less (1,260 orders) | 16.90% |
| Promised in more than 30 days (19,872 orders) | 4.96% |

Late rate by region: Northeast 12.72%, North 8.57%, Central-West 6.53%, Southeast 6.12%, South
5.90%.

The promise is the interesting part, not the lateness. 79% of orders arrive more than a week
before the date the customer was given, so the late rate is what happens when a two-week buffer
is not enough. And it is not the delay that costs: orders 1-3 days late still average 3.29 out of
5, but at 4-7 days late the average is 2.10 and two thirds of them get 1-2 stars.

![Late rate by state](outputs/late_rate_by_state.png)

![Late rate by month](outputs/late_rate_by_month.png)

November 2017 and February to March 2018 are the two bad stretches. In the 2018 one the handover
rate stayed in its normal band while the carrier leg ran at 13.4 and 13.0 days, against 6.5 by
June, and order volume was flat. That points at transport, and it is as far as this data can take
that argument.

![Review score by delay](outputs/review_score_by_delay.png)

One check that did not work out: distance looks like a driver across states
(11.7% late beyond 1,500 km against 6.3% at 150-400 km), but inside a single state it makes no
difference at all (4.5% under 100 km, 4.9% at 100-400 km, 3.1% beyond). So distance is partly
standing in for which state route a parcel is on. 478 orders have no usable zip match and are
reported as their own row rather than folded into a bucket.

## Data quality: what is missing, and what that does to the numbers

Every rate here is computed on orders that are actually delivered, and the missing values are
counted and reported rather than folded into an "on time" bucket. The audit:

| | Orders | Share of 99,441 |
|---|---|---|
| Delivered, with a delivery timestamp: the analysis base | 96,470 | 97.0% |
| Still in transit when the data ends (shipped, invoiced, processing, created, approved) | 1,729 | 1.7% |
| Canceled | 625 | 0.6% |
| Unavailable from the merchant | 609 | 0.6% |
| Marked delivered but with no delivery timestamp | 8 | 0.01% |

Inside the 96,470 delivered orders:

- **Promise date missing: none.** Not one order. So the late rate needs no correction for a
  missing promise, and 6.77% is computed on the full base.
- **Carrier handover timestamp missing: 1 order.** That order is not counted as an on-time
  handover: the flag is left empty for it and it is reported on its own line, so the handover
  comparison runs on the 96,469 orders where both dates exist. Late handover is 8,723 of those,
  9.04%. Treating the unknown order as on time would give 9.04% as well, so no figure on this
  page moves; the code just no longer assumes it either way.
- **Review missing: 646 orders, 0.67%.** Review averages are computed on the 95,824 orders that
  have one, which is why the late-order review figure covers 6,381 orders and not 6,534.
- **Distance missing: 478 orders, 0.50%.** These appear as their own row in the distance query
  and are never counted inside a distance bucket.

Two rates come out of this, and both are honest:

- **6.77%**: late among orders that were delivered. This is the number on the CV and the one to
  quote. It is a floor, because an order that never arrived is not in it.
- **8.99%**: did not arrive by the promised date, counting the 2,346 non-canceled orders that
  never reached "delivered" as misses. That is an upper bound, because 1,729 of them were still
  in transit when the dataset ends. Quoting it without that caveat would be wrong.

## What I would do about it

1. Make the promise depend on the route. One flat date across a country this size is why the
   Northeast runs at 12.7% late while Sao Paulo sits on two weeks of unused buffer.
2. Track seller handover as its own number. It is the one leg a marketplace controls directly and
   a late handover nearly quadruples the late rate.
3. Stop treating lateness as a delivery problem. 62% of late orders end at 1-2 stars, which makes
   it a review-score problem with a delivery cause.

## Running it

```
pip install -r requirements.txt
python analysis.py
```

`analysis.py` downloads the nine CSVs into `data/` if they are not there, checks every row count
against the published dataset, loads them into DuckDB, runs the queries in `queries.sql`, prints
each result and writes the three charts into `outputs/`. Under a minute end to end.

## The Power BI build kit

`powerbi/` is a build kit, not a finished report. There is no `.pbix` file in this repository and no dashboard has been published. What is there is everything needed to build the two-page report yourself, in about an hour, with the same numbers as the analysis above.

- [`powerbi/olist-powerbi-guide.pdf`](powerbi/olist-powerbi-guide.pdf): a 13-page step-by-step guide, in Arabic, from installing Power BI Desktop to a finished local file.
- [`powerbi/olist-measures.dax`](powerbi/olist-measures.dax): the 32 DAX measures, each with the value its card should show with no filters applied, so a wrong model or a wrong column type shows up as a wrong number instead of a plausible one.
- [`powerbi/powerbi-star-schema.zip`](powerbi/powerbi-star-schema.zip): the six tables to import, FactOrders, FactOrderItems, DimCustomer, DimProduct, DimSeller and DimDate, built from the same data as `analysis.py`.
- [`powerbi/olist-dashboard-page1.png`](powerbi/olist-dashboard-page1.png) and [`powerbi/olist-dashboard-page2.png`](powerbi/olist-dashboard-page2.png): the design target for the two pages, meaning the intended layout and charts. They show what the report is meant to look like. They are not screenshots of a report that exists.

## What this cannot tell you

- **Which carrier was responsible.** There is no carrier id in the data. The carrier leg is
  inferred from two timestamps, so I can show when it stretched and never who did it.
- **Why February 2018 happened.** Volume was flat and the handover rate was normal. I can show
  the leg stretching. I cannot show the cause.
- **Real road distance.** Distance is straight-line between zip-code centroids, averaged over
  every geolocation point for that prefix. Fine for ranking routes, not a number to quote as
  kilometres driven.
- **The true late rate.** Only delivered orders are counted, 96,470 of 99,441. Cancelled and
  never-delivered orders are out, which makes 6.77% a floor and 8.99% the pessimistic ceiling.
- **What lateness costs in money.** There is no cost per order beyond freight, so the cost is
  measured in review scores.
- **Anything current.** The data ends in August 2018.

Two definitions worth arguing about, since they move the numbers:

- **Late is a date comparison, not a timestamp one.** The promised timestamp is always midnight,
  so comparing timestamps would count a parcel that lands at 3pm on the promised day as late and
  give 8.11% instead of 6.77%. I went with dates because that is what the customer was told, but
  the other reading is defensible.
- **A late handover is per order, not per item.** It uses the earliest ship-by date among the
  order's items, so a multi-item order is flagged if the carrier was late for any one of them.
  Splitting it per item would be more precise and would have made the rest of the analysis
  messier.

Data: the Brazilian E-Commerce Public Dataset by Olist, CC BY-NC-SA 4.0, on Kaggle and mirrored
in Olist's own GitHub organisation at `github.com/olist/work-at-olist-data/tree/master/datasets`,
which is what the script downloads.
