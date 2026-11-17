"""Ingestion as one replaceable stage (plan section 9a, lane `m2f-ingestion`).

An outside ingestion product delivers a submission as structured data, in the published
shape (`DeliveryIn`, `docs/contracts/delivery.md`), to `POST /api/ingestion/deliveries`,
with the key of a sender the administrator issued. The delivery is stored unchanged,
then lands through the same checks and writer as the built-in reader's values.

- `keys.py`: issuing and checking a sender's key (stored only as a hash);
- `senders.py`: senders, their keys and revoking them;
- `deliveries.py`: taking a delivery in and landing it as a submission.
"""
