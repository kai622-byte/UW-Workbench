# Industry note: wholesale distribution

Part of the skill `industry-notes`. For a wholesaler, distributor, importer or online seller of goods made by others.

Where the weight usually sits: commercial auto, where the insured delivers on its own trucks; workers compensation, from picking, loading and drivers unloading at customers' sites; general liability, which turns on whether the insured only passes goods on or stands in the maker's place.

## Establish first

- What is distributed, by kind and brand, and where it comes from.
- Whether the insured brings anything in from abroad in its own name.
- Whether it alters, repacks, relabels, assembles, mixes or sells anything under a name of its own.
- The customers: shops, contractors, industry, the public, online marketplaces.
- Storage: its own warehouse, another firm's warehouse, or shipped straight from the maker.
- Delivery: its own fleet, outside carriers, parcel or collection by the customer.
- Whether it installs, services or rents out what it sells.
- What each address is: warehouse, cross-dock, showroom, office, yard.

## Where to look, line by line

**Workers compensation**
- Warehouse work and driving, against the classes the payroll sits under. Payroll mostly under office and sales classes beside a staffed warehouse is the mismatch to look for.
- Drivers who unload: strains and falls at customers' sites in the loss runs (`get_losses`).
- Lift trucks, high racking, cold rooms: what the documents and postings show, against the description.
- Assembly, cutting or mixing in the warehouse, against a description as a distributor.
- Temporary labour at busy seasons.

**Commercial auto**
- The vehicle schedule (`get_facts`: type of vehicle, truck size, radius, garaging state), against every count another document or the carrier registration record gives.
- The radius stated, against the map of branches and the territory of customers.
- Routes: stops in a day, timed deliveries, night delivery, as contracts and postings describe them.
- The count of drivers beside the count of power units, and what the documents say of shifts.
- Sales staff who drive; trucks rented and carriers hired at busy seasons, and the agreements for them.
- Hauling for others on the return leg, or authority to haul for hire on the record, against a statement that the fleet carries only the insured's goods.
- Hazardous goods carried.
- Each crash on the public record, against the loss run (the skill `reading-loss-runs`, section 4).

**General liability**
- Goods brought in from abroad in the insured's name, and goods sold under its own name, against a description as a seller of others' goods.
- Changes made to goods before sale.
- Agreements with suppliers and their certificates: which are among the documents. With none, how liability sits between the insured and its suppliers is unknown.
- Sales to the public and through marketplaces, against the customers the application states.
- Recalls of the brands carried and under the insured's own name.
- Showrooms and collection counters; installation, rental and repair.

## Mismatches that recur

- The submission says "distributor", and the insured's pages show assembly, blending or brands of its own.
- Payroll sits under office and outside sales classes, and a staffed warehouse is on record.
- The vehicle schedule differs from the count the carrier registration record gives.
- Another firm's warehouse or a second premises is not among the premises.
- A separate online brand or trading name sells to the public and is not a named insured.
- Installation, rental or repair has no class and no receipts.
- Goods are described as made at home, and the insured's own pages or the regulator's records show them brought in from abroad.
- A crash on the carrier's public record has no matching claim.

## Public sources that answer

The federal motor carrier registration record and the same agency's safety record; the product, food and drug, and vehicle safety regulators' recall searches; marketplace storefronts and brand sites, which may be apart from the company's own site; makers' lists of authorised distributors; the workplace safety agency's inspection search by warehouse address; driving and warehouse job postings.

## What would settle what stays unknown

- For which products the insured brings goods in under its own name, and from where.
- Which products carry its own name, and what is altered, repacked or assembled before sale.
- The agreements and certificates of the largest suppliers.
- The vehicle schedule with each unit's size and garaging, leased units and owner-operators included.
- The written driver hiring criteria and the date of the last review of driving records.
- How much of delivery is on its own trucks, and the longest regular route.
- How much of sales goes through marketplaces or straight to the public.
