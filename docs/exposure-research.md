# Exposure research, and a proposal for the data dictionary

Written on 18 November 2026 for plan Step 5, "The owner's notes of 18 November 2026" (design decision 20). It is planning only. It ends in a proposal (section 6), with the owner's decisions on every point of it (section 8), for the depth contract step to write into `docs/contracts/whole-path.md`. Nothing here is built, and nothing here changes the contract until then. Revised the same day after the owner's replies to the decisions (section 8) and the owner's workbook of exposure measures for the portfolio (section 6.10).

## 1. In short

- **What the bureaus measure by.** General liability: one measure per class, mostly sales, payroll or area, with a few others. Workers compensation: payroll, by class and by state. Commercial auto: the vehicle, counted by its size, use and radius, with money measures for hired vehicles. Property: the amount of insurance, by building and by kind of cover. Excess has no measure of its own: it is judged from what lies under it.
- **What the underwriter needs** is narrower than what rating needs and wider than the one rated measure: the size of each line, its shape (by class, state, type or premises), how it has moved over the years, and the losses set against it.
- **Proposed records:** one `exposure` record for every measure that is an amount (it takes the place of `liability_exposure`), one `exposure_period` record for a measure in an earlier policy year, an `underlying_policy` record for excess, four more attributes on `vehicle_group`, and class tables as loaded data. Property needs no new record.
- **Class codes.** The schema does not care whose codes they are: a class table is data that is loaded. At home the classes are our own, for general liability and for workers compensation. The bureaus' tables are loaded after the move to work (the owner, 18 November 2026); that is a load, not a schema change. Vehicles and buildings keep our own labels.
- **The portfolio.** The owner's workbook lists the measures and views a portfolio review wants. Most of the exposure views can be built from the records proposed here; every view that needs premium, a rate or an expected loss cannot, and waits for the carrier's system of record (section 6.10).
- **The bureaus' class tables were not read.** The owner does not have them to hand and they come in at work. The research rests on public material only; section 9 says what is checked against the tables then. Nothing in the proposal's shape depends on that check.

The owner's decisions are listed in section 8.

## 2. What this worked from

Public material only: the Casualty Actuarial Society's study note on ratemaking (the chapter on exposures), one state's published commercial auto manual, trade glossaries and articles, and an actuarial issue brief on workers compensation. They are listed in section 10 with what each was used for.

The manuals of ISO and NCCI are licensed and were not read. What is said below about them comes from the public sources, in our own words, and holds no bureau code and no bureau wording. Two statements could be taken only from a search summary, because the page behind it would not open; they are marked "to confirm".

## 3. What an exposure measure is, and what it is for here

A bureau's exposure base is the quantity a rate is applied to. A good one moves with the expected loss, can be checked (it is audited after the term), and has history behind it; that is why they rarely change. The workbench applies no rate, so it uses the same quantities for three other things:

1. **Size.** How large is the risk on this line: 4.6M of sales, 1.2M of payroll, 23 power units, 48.2M of insured value.
2. **Shape.** Where the size sits: by class, by state, by type of vehicle, by premises. Two risks of the same size differ when one has 80% of its payroll in its most hazardous class.
3. **Movement, and losses against it.** The measure by policy year shows growth or shrinkage, and lets the losses of a year be read per unit of exposure. A year with twice the claims on twice the payroll is not a worse year.

Three properties of the measures shape the data:

- **Estimated or audited.** The figure for the term asked for is always an estimate. A figure for an earlier year may be the estimate made at its start or the audited figure after its end. The two can differ widely, so each earlier year says which it is.
- **Money measures drift with prices.** Payroll, sales and insured values rise with inflation with no change in the risk; counts (vehicles, employees, area) do not. The actuarial source is explicit that a claim rate set against an inflation-sensitive measure hides part of the change unless the exposure is put on one level. This matters for the "developed and trended" view (section 6.7).
- **Missing is not zero.** A class named without its amount, or a year with no figure, is "unknown" and counted.

## 4. Line by line

"Held" is what the workbench holds today. "Proposed" is what section 6 adds.

### General liability

| | |
|---|---|
| The bureau measures by | One measure per class, set by the class table. The common ones: sales, payroll, area. Others: the cost of work let out to subcontractors or of a construction project, admissions, a count of living units, a unit of the class's own (a person, a mile), and total operating expenditures for bodies with no sales (the full list is "to confirm" against the owner's table). Premises and operations, and products and completed work, are rated apart but on the class's one measure |
| The underwriter needs | Each class with its measure and amount, to see which operations carry the weight. The totals of sales, payroll and area whatever the classes are measured by, because each says something different (products exposure follows sales; work on others' premises follows payroll; the public on the premises follows area). The cost of subcontracted work, because it shows how much of the work is done by others. The state. The measure by year |
| Held | `liability_exposure`: class, one measure (payroll, sales or area) and an amount, for the term asked for. The insured's annual revenue, payroll and employees, as one figure each |
| Proposed | The class rows move to `exposure`, with a state, a premises where given and the wider list of measures. A year's figure in `exposure_period`. General liability payroll is its own figure: it is counted by other rules than workers compensation payroll, so neither is ever copied from or added to the other |
| Best shown | The totals as figures; a bar by class; a bar by state when there is more than one; columns by year with the change from year to year |

### Workers compensation

| | |
|---|---|
| The bureau measures by | Payroll, by class and by state. A handful of classes are measured by a count instead ("to confirm" which, from the owner's table). Class codes belong to a jurisdiction: most states use NCCI's, about a dozen have a bureau of their own with its own table, and in four states (North Dakota, Ohio, Washington, Wyoming) the cover is bought only from a state fund |
| The underwriter needs | Payroll by class and state: it is the whole picture of what the employees do and where. The number of employees beside it, because payroll per employee shows whether the classes are believable and frequency reads better per employee. The largest class by payroll. The share in each state. Payroll by year |
| Held | The insured's annual payroll and employees, one figure each. No class, no state split |
| Proposed | `exposure` rows for the line: class, state, payroll, and employees where given, at a premises where given (the employees at one address are what an accumulation is judged by). Years in `exposure_period`. Class tables by jurisdiction, with each class's group and hazard group where the table gives them |
| Best shown | Payroll and employees as figures, payroll per employee beside them (worked out, never stored); a bar by class with the largest named; a bar or the map by state; columns by year |

The experience modification is not an exposure measure. It is a rating factor, and it is also the plainest published reading of an insured's loss record. It is left out of this proposal; if the owner wants it on the file it can be a field the CUO adds (`custom_field`, a number on the workers compensation line), which needs no contract change.

### Commercial auto

| | |
|---|---|
| The bureau measures by | The vehicle: each power unit for a year, classed by size (weight bands), business use (carrying the insured's own people and tools; delivering to households; other carrying of goods), radius (within 50 miles, 51 to 200, beyond 200) and where it is garaged. A risk of five or more power units is treated as a fleet. Trailers are counted apart from power units. Hired vehicles are measured by what the insured pays to hire them; vehicles the insured does not own, driven on its business, by the number of employees. Buses are sized by seats. Large hauliers are sometimes measured by miles or receipts instead |
| The underwriter needs | Power units and trailers, apart. The split by size, use and radius. The states where the vehicles are garaged. The number of drivers, set against the number of power units. The cost of hire, when vehicles are hired. Power units by year |
| Held | `vehicle_group`: type, truck size, radius, count. Trailers cannot be told from power units, and use and garaging state are not held |
| Proposed | `vehicle_group` gains truck, tractor or trailer, business use, garaging state and the group's total value (what physical damage is measured by; it rises with vehicle prices, unlike the count). A `vehicle` record for the list of vehicles, each with its identification number and model year. Drivers, cost of hire, miles and a haulier's receipts as `exposure` rows on the line. Power units by year in `exposure_period` |
| Best shown | Power units, trailers and drivers as figures, drivers per power unit beside them; bars by type and size, by radius and by use; the map by garaging state; columns by year |

A list of the vehicles by identification number is held, so that each vehicle's age can be found from its number (the owner, 18 November 2026). It holds the number, the model year, and the make and model as the schedule prints them (depth contract 14, the owner, 22 November 2026), and nothing else of a rating schedule. No list of drivers (section 7).

### Excess

| | |
|---|---|
| The bureau measures by | Nothing of its own. Excess is priced from what lies under it: the underlying lines' limits, their exposure and their premium |
| The underwriter needs | What the excess sits on: each underlying policy with its line, carrier, term and limits, and the point where the excess attaches. Whether the underlying limits are those the carrier asks for. The exposure of the underlying lines themselves, which are those lines' own measures |
| Held | The excess limit asked for |
| Proposed | `underlying_policy`: line, carrier, term, limits and the premium of that policy as the submission reports it (the owner, 18 November 2026). The attachment point as a field of the line. The underlying lines' measures are ordinary `exposure` rows, held whether or not that line is asked of us |
| Best shown | A small table of what is underneath, in the order of the tower, with the attachment point; then the underlying lines' rows of this same topic |

This amends the contract's "no schedules of … underlying policies" (E5). The underlying premium is another carrier's price for another policy, read from the submission; it is the plainest sign of how the market below weighs the risk. Holding it amends the rule that a premium is stored only in an outcome (design decision 6, amended with this proposal). The workbench shows it and does nothing else with it: no share of it, no rate from it, no estimate of a price for the excess.

### Property

| | |
|---|---|
| The bureau measures by | The amount of insurance, by building and by kind of cover (the building, its contents, business income). Construction, occupancy, protection and surroundings class the building; they are not measures |
| The underwriter needs | Insured value in total and by premises, by state, by construction and by hazard grade. The largest premises as a share of the whole. Value for each square foot, which shows whether a building is insured to its value. Insured value by year |
| Held | All of it for the term asked for: `location`, `building` with the three values, area, construction and protection; grades per location |
| Proposed | No new record. Insured value by year in `exposure_period`. Value per square foot and the largest premises' share are worked out, not stored |
| Best shown | As built in the property topics; the Exposure topic repeats the total and adds the catastrophe and crime rows of `docs/screens.md` section 12, and the columns by year. Since 2 December 2026 (plan section 14, point 65) the columns by year are under Insured values, in Property exposures, and the grades under Hazard and crime grades alone |

## 5. Class codes: ours or the bureaus'

Today the synthetic world has its own general liability classes (`GL-nnnn`, each with its measure) and no workers compensation classes at all.

What a class table gives the workbench: the description of a code, the measure the class is measured by, and a check that a code read from a document exists. A real submission carries the bureaus' codes whatever the workbench does, and the class code is already text. So:

1. **The schema takes any table.** A class table is loaded data (design decision 9), one current table per line and jurisdiction, each row a code, a description and a measure. The exposure row holds the code as given. A code that is not in the table is a finding on the value; it is never dropped.
2. **The synthetic world (decided by the owner, 18 November 2026).** Our own tables at home: the present `GL-nnnn` list, and an invented `WC-nnnn` list of the same kind with payroll as its measure, each class with a group and a hazard group of our own invention so the views that cut by them can be shown. The bureaus' tables are loaded after the move to work, where the generator is not used. Nothing of a bureau's enters the repository before then.
3. **Where our own labels stay.** Vehicles keep the workbench's words (type, size, use, radius): the bureau's vehicle class code is a rating code built from those same parts. Buildings keep the construction vocabulary and the free-text occupancy. Excess has no classes.
4. **Rules for the licensed tables,** following the plan: they are read only from the owner's files; no code or wording of a bureau is written from memory, in a test, a fixture, a prompt or a document; a test that needs a known class reads it from the file or uses a table of our own; a screen shows a table's descriptions only from the loaded table.

## 6. The proposal for the data dictionary

Conventions as in contract section 4. Every value below has a fact beside it; a value with no evidence is marked unevidenced.

### 6.1 Changes to records that exist

| Record | Change |
|---|---|
| `liability_exposure` | Becomes `exposure` (6.2). Its rows are kept, with line general liability. The record a rule applies to is renamed with it (6.5) |
| `ExposureBasis` vocabulary | Becomes `ExposureMeasure`: `payroll`, `sales`, `area`, `subcontracted_cost`, `admissions`, `units` (living units), `each` (a unit of the class's own, named in `unit_label`), `operating_expenditures`, `employees`, `drivers`, `cost_of_hire`, `miles`, and for an earlier year only `power_units` and `insured_value`. Our own words; the kind of each (money, area, count, distance) is fixed in code |
| `vehicle_group` | `unit` (`truck`, `tractor`, `trailer`; trucks, tractors and trailers only), `business_use` (`service`, `retail`, `commercial`; the same), `garaging_state` (two letters), `total_value` (money: the group's vehicles at cost new or stated amount, as given). All four may be empty. A power unit is any vehicle that is not a trailer. Labels only, as before: no bureau codes, weights or distances |
| `submission.requested_coverage` | The excess block gains `attachment_point` (money) |
| `insured` | No change. Annual revenue, payroll and employees stay as the size of the business. They are never put in place of a line's measure; where a line has no rows the topic may show them beside it, named as the insured's totals |
| `building` | `roof_year` (the year the roof was laid or last replaced, may be empty). Roof age is worked out against the effective date, never stored |
| `location` | No change. The hazard subjects of `location_grade` gain `wildfire` (6.10) |
| `loss_period` | No change. A year's exposure is matched to it by line and dates (6.7) |
| `outcome` | Gains the premium for each line (the owner, 18 November 2026), in a new record `outcome_line_premium` (6.2). `premium` stays as the one figure for the submission, for an outcome reported without a split. `OutcomeSource` gains `system_of_record` |

### 6.2 New records

| Record | Fields | Notes |
|---|---|---|
| `exposure` | `submission_id` →; `line`; `class_code` (text, may be empty); `class_description` (as the document gives it, may be empty); `state` (two letters, may be empty); `location_id` → (may be empty); `measure`; `unit_label` (what is counted, for `each`); `amount` (may be empty) | One measure of one line for the term asked for: a class's sales, a class and state's payroll, the line's drivers. `line` is the line the measure describes, which need not be a line asked of us (the general liability under an excess). An amount that was not given is empty: the class is shown with "unknown". At most one row per line, class, state, premises and measure. A row's line and measure are part of what it is: general liability payroll and workers compensation payroll are two rows and two figures |
| `exposure_period` | `submission_id` →; `line`; `measure`; `period_start`; `period_end`; `amount`; `kind` (`estimated`, `audited`, `not_stated`) | One measure of one line in an earlier policy year, as a total for the line. A row exists only where a figure was given. At most one row per line, measure and start date. A year by class is not held (7) |
| `vehicle` | `submission_id` →; `vehicle_group_id` → (may be empty); `vin` (text, 17); `model_year` (may be empty); `model_year_from` (`vin`, `document`); `make`, `model` (text, may be empty: as printed, never read from the number; depth contract 14) | One vehicle on the list a submission supplies. The model year is read by code from the identification number where the number is well formed (its tenth character; where that character allows two years, the later one that is not after the year after the effective date, so next year's models read right: the owner, 20 November 2026), else taken as the document gives it; a number that fails its check digit is a finding and is kept. Age is worked out against the effective date, never stored. At most one row per submission and number. A group's `count` stays what the submission states: the list may be shorter, and the topic says how many vehicles have no age. Nothing else of the vehicle is held: no value, no weight, no driver. This amends "no schedules of vehicles" (contract section 4.2, plan section 8) |
| `underlying_policy` | `submission_id` →; `line` (`general_liability`, `commercial_auto`, `employers_liability`, `excess`, `other`); `description` (for `other`, and for a lower excess layer what it sits on); `carrier`; `period_start`; `period_end`; `limit_each` (each occurrence, each accident or combined single limit); `limit_aggregate`; `premium` (money, may be empty) | One policy under the excess asked for. `premium` is that policy's premium exactly as the submission reports it, with its fact and source; empty when not given, shown as "unknown". It is shown and never calculated with |
| `outcome_line_premium` | `outcome_id` →; `line`; `premium`; `source` (`person`, `import`, `synthetic_history`, `system_of_record`); `recorded_by_user_id` → (empty for an import); `reported_on` | The premium of one line of a recorded outcome, exactly as reported. At most one row per outcome and line. A person or the outcome import enters it first; a later figure from the carrier's system of record takes its place, and the change is logged with both figures, so the earlier one is not lost. A line with no row is "unknown"; the lines are not summed into the submission's premium and the submission's premium is not split across them. Never calculated, never estimated, read by no rule and no score |
| `class_table` | `line`; `name`; `source` (`own`, `licensed`); `states` (JSON list; empty means every state with no table of its own); `filename`; `sha256`; `loaded_by_user_id` → (empty for the seed); `row_count`; `is_current` | One load of a class table. At most one current table per line and state. `licensed` marks a table whose codes and wording appear only from the loaded file |
| `class_row` | `table_id` →; `code`; `description`; `measure` (may be empty); `unit_label`; `group` (may be empty); `hazard_group` (may be empty) | A lookup: what a code means, what the class is measured by, and the bureau's own grouping of the class where the table gives it (for general liability the class group; for workers compensation the industry group and the hazard group, which sorts classes by how severe their claims run). Labels only. No rate, no loss cost, no factor |

Who loads a class table: whoever may load the profitability table (`config:edit`), logged, without approval (as contract decision P16 has it for that table). A class table moves no score.

### 6.3 The field schema

Additions to `app/extraction/fields.py`; the published shape of a delivery (`docs/contracts/delivery.md`) gains the same paths.

| Path | Type | Label | Arrives |
|---|---|---|---|
| `exposures[i].line` | choice | Line | Built-in reader (application); delivery; a person. Read as general liability when a general liability application gives none, so what is read today still lands |
| `exposures[i].class_code`, `.class_description`, `.state`, `.location_number`, `.measure`, `.unit_label`, `.amount` | text, text, text, integer, choice, text, number | Exposure | The same. `.measure` and `.amount` take the place of `.exposure_basis` and `.exposure_amount` |
| `exposure_periods[i].line`, `.measure`, `.period_start`, `.period_end`, `.amount`, `.kind` | choice, choice, date, date, number, choice | Exposure in an earlier year | Built-in reader (application, loss run); delivery; a person |
| `vehicles[i].unit`, `.business_use`, `.garaging_state`, `.total_value` | choice, choice, text, money | Vehicles | Delivery; a person |
| `vehicle_list[i].vin`, `.model_year`, `.make`, `.model`, `.vehicle_type`, `.truck_size`, `.unit` | text, integer, text, text, choice, choice, choice | Vehicle | Built-in reader (a schedule of vehicles, a new document type); delivery; a person. Make and model as printed (depth contract 14). The last three place the vehicle in its group and are not stored on it |
| `underlying[i].line`, `.description`, `.carrier`, `.period_start`, `.period_end`, `.limit_each`, `.limit_aggregate`, `.premium` | choice, text, text, date, date, money, money, money | Underlying policy | Built-in reader (application); delivery; a person |
| `coverage.excess.attachment_point` | money | Excess attaches at | Built-in reader; delivery; a person |

The reader's prompts for the application and the loss run change, each with a new prompt version. The checks gain: a class code not in the current table for its line and state; a measure that is not the one the table gives for the class (a finding, the value is kept); an earlier year whose dates overlap another row of the same line and measure.

### 6.4 What is worked out and never stored

Totals by line and measure; shares by class, class group, hazard group, state, type, radius and premises; the largest class; payroll per employee; drivers and miles per power unit; whether the vehicles make a fleet (five or more power units); employees at one premises; insured value per square foot; the age of each vehicle and the spread of ages; the age of each roof; the band of size a risk falls in; the change from year to year; claims and incurred losses per unit of a measure (6.7). A total is known only when every row behind it has its amount; otherwise the screen says "at least" with the count of unknowns, as insured values do today (contract decision P31), and a rule that needs it could not be evaluated.

**Unlike measures are never added** (the owner, 18 November 2026). A total is of one measure on one line. Sales, payroll and area do not sum; general liability payroll and workers compensation payroll do not sum and neither stands in for the other; `each` is totalled only inside one class. Where a screen shows several measures it shows them side by side, one figure or one chart each. Adding across classes of different measures needs premium or an expected loss, which the workbench does not hold (6.10). **Size bands are suggested from what the view shows** (the owner, 18 November 2026). Code, not a model, proposes the cut points from the spread of the measure across the risks in the view: equal shares of the risks, each cut rounded to a round figure, five bands unless the view holds too few risks. The person may move a cut. The bands in use are part of the view's address, so a saved view keeps its bands and two people looking at the same address see the same ones. A view on suggested bands says so, because its bands move as the book does; to compare periods, save the view.

Every figure says which kind it is: a money measure rises with prices, a count does not, and growth is read apart for the two.

### 6.5 The fields a rule can test

| Rule applies to | Fields |
|---|---|
| An exposure (was: a liability exposure) | `class_code`, `state`, `measure`, `amount`. The rule's line says which line's exposures it reads; a rule written for a liability exposure reads as line general liability, with `exposure_basis` and `exposure_amount` read as `measure` and `amount` |
| A requested line | General liability: `sales`, `payroll`, `area`. Workers compensation: `payroll`, `employees`. Commercial auto: `power_units`, `trailers`, `drivers`. Excess: `attachment_point`. Each is the line's total of that measure |
| A vehicle group | Adds `unit`, `business_use`, `garaging_state`, `total_value` |
| A vehicle (new) | `model_year`, `vehicle_age`. It belongs to the commercial auto line |
| A building | Adds `roof_year`, `roof_age` |
| An underlying policy (new) | `line`, `limit_each`, `limit_aggregate`. It belongs to the excess line. `premium` is not a rule field: no rule and no score reads a premium |

The owner expects rules on things outside this table (18 November 2026). The example given: a flag when more than half of the roofs are over 15 years old. That rule needs two things the workbench lacks, and neither is special to roofs.

**A value that is not held.** The roof's year is not a field of a building. Agreed: `building.roof_year`, read from the statement of values, with `roof_age` worked out against the effective date as `years_in_business` is today. A vehicle's `model_year` and `vehicle_age` are rule fields of a vehicle in the same way. More generally, agreed: every field the data dictionary holds on a record a rule can apply to is a rule field unless the dictionary says otherwise, so a new field does not wait for a second decision. The exceptions are the premiums (an underlying policy's and an outcome's), which no rule and no score reads.

**A rule about a share of the records.** The rule format tests one record at a time; it cannot say "more than half of". The owner agrees with a second form of rule, and has set every revision of the rule format aside until it has been discussed inside the carrier (18 November 2026). So what follows is kept as the proposal for that discussion. It is not part of the depth contract step, and plan section 10 and contract section 5 are unchanged. Until it is decided, such a rule is a note for a person. The second form, still data, with no code and no expression:

| Part | Holds | In the example |
|---|---|---|
| The records counted | One kind of repeating record of the submission | buildings |
| Conditions | As in any rule: field, comparison, value; all must hold on the same record | roof age greater than 15 |
| Counted by | The number of records, or one of the record's own amounts | the number of buildings (or their insured value) |
| The test | The share meeting the conditions, compared with a percentage | greater than 50% |
| Outcome, message, passage | As in any rule | flag |

It serves the other lines the same way: the share of power units on long distance, the share of payroll in one class or one state, the share of insured value at a high flood grade (once grades are rule fields, as the owner's notes already ask). Worded in plain words by code, as every rule is.

A record whose value is missing is neither counted as meeting the conditions nor as failing them. The rule fired if the records known to meet them already pass the percentage; it did not fire if they could not pass it even were every unknown record to meet them; otherwise it could not be evaluated, and names the records and the field missing. Counting by an amount, a record with no amount makes the share unknown in the same way.

Also set aside for the same discussion: a comparison between years (growth of a measure), and a ratio of two measures (drivers for each power unit). Each would be a named worked-out field of a line, added to the catalogue with its own rule for what is missing.

Not set aside, since they add fields and change no format: the fields of the table above, roof age, vehicle age, and every held field as a rule field.

### 6.6 Actions

A person adds, corrects or removes an exposure row, an earlier year and an underlying policy, with a reason for a removal, as the owner's notes already ask for premises: three action rows in the stage and action table for the depth contract step, under the permission that corrects a value today. Loading a class table is a configuration action (6.2).

### 6.7 Losses against exposure

The "developed and trended" view of `docs/screens.md` section 12 sets a year's losses against that year's exposure. Proposed:

- A rate is shown for a year only when an `exposure_period` of the same line starts and ends within 31 days of the `loss_period`. Otherwise the two are shown side by side and the rate says "periods differ". The workbench does not prorate. A year that several loss runs share has no rate.
- The measure the losses are set against is chosen on screen from those that have years: by default sales for general liability (payroll, then area, when sales has none), payroll for workers compensation, power units for commercial auto, insured value for property. Excess shows none of its own.
- The scale is the screen's (per 1M of sales, payroll or insured value; per power unit; per 100 employees). It is not a bureau's rating unit and nothing is rated.
- The pricing actuary's factor table (plan Step 5, "Losses developed and trended") should carry, beside the development and trend factors, an exposure trend by line and money measure, so that the developed and trended view compares years on one level. Counts take none. Without the factor the view says the exposure is as reported. This is a suggestion to that item's part of the contract, not a new record here.

### 6.8 The topic on screen

It follows the sketch in `docs/screens.md` section 12, with these changes: each line opens to its rows; an earlier year says estimated or audited; the excess row is the tower.

```
Exposure                                                     the term asked for · estimates
 General liability      Sales 4.6M ▸   Payroll 1.2M ▸   Area 212,000 sq ft ▸        1 of 5 classes: amount unknown
                        by class ▂▅▇▃   by state ▇▂     by year ▂▃▅▇  2023 audited … 2026 estimated · 2 years unknown
   ▸ Class   Description   State   Measured by   Amount   Source                    the shared table
 Workers compensation   Payroll 1.2M ▸   Employees 84 ▸   14,300 a head             largest class: ‹code› 61% of payroll
                        by class ▂▇▃    by state ▇▂ map   by year ▂▃▅▇
 Commercial auto        Power units 23 ▸   Trailers 9 ▸   Drivers 26 ▸   1.1 drivers a unit    Cost of hire 40k ▸
                        by type and size ▇▅▂   by radius ▅▇▂   by use ▇▃▁   garaged in GA 19 · SC 4
 Excess                 5M over:  General liability 1M / 2M · premium 41,200 ▸   Auto 1M · premium unknown   Employers liability 1M      attaches at 1M ▸
 Property               48.2M · 4 premises ▸   largest premises 38%   227 a sq ft   by premises ▂▅▇▃   by year ▂▃▅▇   map
 Catastrophe · Crime    as in screens.md section 12
```

Words added to the list in `docs/screens.md`: exposure, measure, estimated, audited, underlying. "Largest class", not the bureaus' term. Charts use the chart tokens, with "unknown" in grey; a renewal's Renewal topic compares each measure with the earlier term by line, class, state and measure.

### 6.9 Synthetic inputs

The generator gains, deterministically: workers compensation classes with payroll and employees by state; the wider general liability measures; trailers, use and garaging state on vehicles; drivers and cost of hire; underlying policies on every excess submission; and three to five earlier years of each line's main measure, in step with the loss periods, some audited, some missing. The application shows them; the loss run shows a year's exposure where a carrier would. The class tables are inputs as section 5 says. Each stage's seed step still runs its own code; nothing is written by hand.

### 6.10 The portfolio, from the owner's workbook

The owner's workbook of 18 November 2026 ("Exposure measures for portfolio analytics", kept in the workspace, not in the repository) lists 60 measures and 27 views for a portfolio review, compiled from public sources. Each was sorted. The workbook's own words (its priorities, its abbreviations, the vendors it cites) are not carried into the workbench.

**Its six rules for charts.** Three are taken as rules for the Exposure topic and the portfolio: never add unlike measures (6.4); show "unknown" on every cut (already the workbench's rule); read growth apart for money measures and counts (6.4). One is taken in part: every chart says what it counts. The workbench counts by submission and by outcome (asked for, quoted, bound), not by policy in force or earned, which need the policy records of the system of record. Two need premium and wait with it.

**Changed in this proposal because of it:** `each` apart from `units`; truck, tractor and trailer apart; the total value of a vehicle group; the list of vehicles, for their age; a premises on an exposure row; the class group and hazard group on a class row; the size band, the fleet and miles per power unit among the worked-out figures.

**Views the proposed records allow** (for the portfolio's depth lane; layouts go to `docs/screens.md` with the contract):

| View | From |
|---|---|
| Exposure by state, one chart per line (insured value, payroll, power units, sales), map and ranked bars | `exposure`, `vehicle_group`, `building` |
| General liability by measure: a panel each for sales, payroll, area and units, by state or class | `exposure` |
| Class and industry mix by exposure; the classes that carry most of it | `exposure`, `class_row`, industry type |
| Risks by size band, with the count and the exposure in each | worked out; bands suggested from the view (6.4) |
| Limits asked for, by band; for excess by attachment point | requested coverage |
| Fleet make-up: size by radius; risks and power units by fleet size; power units by garaging state; vehicle value by size; vehicles by age | `vehicle_group`, `vehicle` |
| Insured value by state, county and postcode; by construction, occupancy, protection and year built, each with "unknown"; by hazard grade; the largest premises; premises and average value | `location`, `building`, `location_grade` |
| Payroll by class and hazard group; payroll by state; payroll per employee by class; employees at one premises | `exposure`, `class_row` |
| Exposure over time, by quarter of the effective date, money measures and counts apart | `exposure`, the outcome |
| Change in each measure on renewals, measure by measure | `exposure` of the linked earlier submission |
| Premium as reported, by line, state and industry type; the share of premium beside the share of exposure on the same cut; premium for a unit of one measure on a line | `outcome_line_premium`, with the measure's own records. Bound or quoted outcomes only, and every figure says "as reported" and how many outcomes lack the line's premium |

**Views that cannot be built, and why.**

- *Need premium by class, or premium earned:* premium by class and the premium of the two parts of general liability; premium size bands by policy; the split of a renewal's change into exposure and rate, which for a line with classes of different measures needs premium by class; loss ratio by segment. The premium for each line of an outcome (6.2) is as far as the workbench goes. These wait for the carrier's system of record (plan Step 5, "Later than the depth pass"; section 12).
- *Would be rating:* manual premium, expected loss and expected loss at today's level (exposure times a rate or a loss cost). The workbench holds no rate and no loss cost (design decision 6). The class group and hazard group stand in for them as the way to read the mix of hazard.
- *Need a model or a source the workbench does not have:* modelled catastrophe loss and its curve; distance to the coast; the hauliers' public register of power units, drivers and miles. Each is an outside source for a later step, under its own licence.
- *The experience modification:* it belongs to the rating step (the owner, 18 November 2026), so it is not a field of the contract and the portfolio does not chart it. The option stays as it was, as a placeholder: a field the CUO may add to the workers compensation line.
- *Rating detail, left out as before:* deductibles; the vehicle's own special industry class; seats; dealers' and garages' measures; capped payroll, hours worked and uninsured subcontractors' payroll; the property rating groups; composite rating.

**One thing for the neighbouring item.** The workbook's catastrophe view rests on wildfire and wind as well as flood and hail. Decided by the owner: one more hazard subject, `wildfire`, with the new crime subjects of the depth contract. Wind is not added.

## 7. Left out on purpose

Rating variables, which stay with the rating system (plan section 2): each vehicle's value, weight and equipment (the list of vehicles holds the identification number, the model year, and the make and model as printed only); a list of drivers and their records; payroll by employee; territory and class rating codes; rates, loss costs and limit factors; deductibles and coinsurance; the experience modification (section 4).

Left for later because the need is not shown yet: an earlier year by class or by state; seats for buses; the valuation basis of a property value; dealers' and garages' own measures. Each is a contract change when asked for.

## 8. The owner's decisions

All given on 18 November 2026.

| | Decision | The owner |
|---|---|---|
| E1 | One `exposure` record for all lines, replacing `liability_exposure`, with `exposure_period` for earlier years | Yes. Every row carries its line and measure; unlike measures are never added or swapped (6.4) |
| E2 | Whose class codes | Our own at home, for general liability and workers compensation; the bureaus' tables after the move to work |
| E3 | The measures of section 6.1, in our own words | Agreed; `each` added from the workbook |
| E4 | `vehicle_group` gains its unit, business use and garaging state | Agreed |
| E5 | An `underlying_policy` record for excess | Agreed: limits, and each underlying policy's premium as reported, shown only |
| E6 | Rule fields of section 6.5, including a rule on an underlying policy | Agreed |
| E7 | A rate against exposure only when the periods agree within 31 days; no proration | Agreed |
| E8 | An exposure trend in the pricing actuary's factor table | Agreed |
| E9 | The experience modification | Stays out: it belongs to the rating step. The option of a CUO-added field stays as a placeholder |
| E10 | Truck, tractor and trailer apart; a vehicle group's total value; a vehicle's age | Agreed, and the age is found from the vehicle's identification number: a `vehicle` record holding the number and the model year (6.2), and from depth contract 14 the make and model as printed. Amends "no schedules of vehicles" |
| E11 | A premises on an exposure row | Agreed |
| E12 | The class group and hazard group on a class row | Agreed: our own invented groups at home, the bureaus' at work |
| E13 | More hazard subjects | `wildfire` only |
| E14 | Size bands | Suggested by code from the spread of the measure in the view; a person may move them (6.4) |
| E15 | A premium for each line of a recorded outcome, as reported, later replaced by the system of record's figure | Decided |
| E16 | A second form of rule, on a share of a submission's records | Yes in principle. Every revision of the rule format waits for discussion inside the carrier; it is not in the depth contract step (6.5) |
| E17 | `building.roof_year`, with roof age worked out | Agreed |
| E18 | Every held field of a record a rule can apply to is a rule field, premiums excepted | Yes |

## 9. Needed from the owner, and left for the move to work

Nothing is open for the depth contract step. Waiting on the owner's discussion inside the carrier: the second form of rule, rules on growth between years and rules on a ratio of two measures (6.5).

At work, when the bureaus' class tables are loaded: that each table gives a measure per class, and how it writes it; the full list of general liability measures against section 6.1; which workers compensation classes are measured by a count; how a state's exceptions are written; whether the tables carry the class group and the hazard group. If a table gives no measure per class, `class_row.measure` stays empty for it and the measure comes only from the document.

## 10. Sources

- The owner's workbook, "Exposure measures for portfolio analytics: GL, auto, property, WC", 18 November 2026, compiled from public sources that it lists (among them a state rate bureau's published workers compensation manual, for what payroll counts and for the classes measured by a count). Kept in the workspace, not in the repository. Used for section 6.10 and the changes it names.

- Werner and Modlin, *Basic Ratemaking*, Casualty Actuarial Society study note, 5th edition: chapter 4 (the criteria for an exposure base; the typical bases by line), chapter 5 (exposure trend for payroll and receipts), chapter 15 (earlier years' exposure put on one level; counts of vehicles not trended). <https://www.casact.org/library/studynotes/Werner_Modlin_Ratemaking.pdf>
- Commonwealth Automobile Reinsurers, *Commercial Automobile Insurance Manual*, section III, rule 52, effective 1 March 2026 (one state's published manual, used for the structure of vehicle classing: fleet from five power units, size, business use, radius at 50 and 200 miles, hired vehicles by cost of hire). <https://www.commauto.com/manuals/commauto/2026/rules/Section3.pdf>
- IRMI glossary, "exposure base". <https://www.irmi.com/term/insurance-definitions/exposure-base>
- USI, "Control costs with accurate exposure bases and classifications", 2025 (general liability measures; what payroll leaves out). <https://www.usi.com/executive-insights/executive-series-articles/supplemental/emerging-business/q2-2025/control-costs-with-accurate-exposure-bases-and-classifications/>
- FC&S, "Bases of Liability Premium", 2012 (the list of general liability measures; the page would not open, so the list is from a search summary and is "to confirm"). <https://propertycasualty360.com/fcs/2012/10/09/bases-of-liability-premium>
- American Academy of Actuaries, issue brief on workers compensation, October 2025, and IRMI, "Rating and statistical bureaus" (which states use NCCI, which have a bureau of their own, the four state-fund states; from search summaries, counts "to confirm"). <https://actuary.org/wp-content/uploads/2025/10/casualty-issuebrief-WorkersComp-100725.pdf>, <https://irmi.com/industries/insurance-industry/rating-statistical-bureaus>
- Virginia Bureau of Insurance, a filed garage declarations form (what cost of hire counts). <https://appspre.scc.virginia.gov/boi/co/pc/auto/09_01_09/CADS3788.pdf>
- Verisk, "For actionable building information, you need to COPE", and Independent Agent magazine on property submissions (construction, occupancy, protection and surroundings class a building; the values come from the statement of values). <https://www.verisk.com/blog/for-actionable-building-information-you-need-to-cope/>, <https://www.iamagazine.com/?p=31996>
- Trade explanations of the schedule of underlying insurance (what an excess policy lists beneath it). <https://www.insurerbrain.com/wiki/Definition:Schedule_of_underlying_insurance>
