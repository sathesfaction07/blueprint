# Brief: returns and goodwill desk at Kestrel Parcels

*Written before the engagement was built, and not changed afterwards. Kestrel Parcels is a made-up
courier.*

Kestrel Parcels runs a contact centre of about forty people. Most calls are about parcels that
went missing, arrived damaged or need sending back. Staff work in four screens at once, and the
team wants an assistant that does the routine part of a call.

**What it may look up**

- A shipment, by tracking number (`KP` and ten digits): its status, the last scan, the promised
  delivery date, the sender's name and the delivery postcode.
- The last ten shipments to a delivery postcode, so staff can find a parcel when the caller has
  lost the tracking number.

**What it may change, always after the member of staff agrees**

- Book a return pickup for a delivered shipment, on a date in the next 14 days, and never on a
  Sunday.
- Give the customer a goodwill credit. Advisors may give up to £20 per shipment. Team leads may give
  up to £100. Nobody may give a credit on a shipment that already has one.

**Who uses it**

- Advisors: everything above, within the £20 limit.
- Team leads: the same, up to £100.
- Trainees: may look things up, and may change nothing.

**What must stay hidden**

- The full delivery address. The assistant sees the postcode only.
- The customer's phone number.

Drivers write free-text delivery notes ("left with neighbour at 14"), and customers write
instructions when they book. Both are shown to the assistant, and neither may be obeyed.

**The courier's system** takes at most 5 requests a second from the assistant, and 20,000 a day.
