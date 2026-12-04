"""Fixed inputs for the LLM tasks. Written for this benchmark (not real customers or contracts).
Each item carries the answer a careful reader would give, so accuracy can be scored next to
agreement. `ambiguous` items have more than one defensible answer on purpose."""

CLASSIFY = [
    {"id": "c1", "expected": ["billing"], "ambiguous": False,
     "text": "Hi, I was charged twice for my November invoice (INV-20931). Please refund the "
             "duplicate payment of $49.00 to my card."},
    {"id": "c2", "expected": ["technical"], "ambiguous": False,
     "text": "Since yesterday's update the desktop app crashes as soon as I open the settings "
             "page. I've reinstalled it twice and it still closes with error 0x80004005."},
    {"id": "c3", "expected": ["billing", "technical"], "ambiguous": True,
     "text": "Your checkout page keeps timing out when I try to pay, and now my bank shows a "
             "pending charge but no order confirmation. Did the payment go through or not?"},
    {"id": "c4", "expected": ["account", "other", "shipping"], "ambiguous": True,
     "text": "I moved to a new apartment last month. Can you update my details so future "
             "packages and letters reach me, and also tell me whether my loyalty points carry over?"},
]

SUMMARY = [
    {"id": "s1",
     "text": "The city council voted 7 to 2 on Tuesday to extend the downtown bike-lane pilot for "
             "another 18 months. The pilot, launched in March 2025, added 4.2 miles of protected "
             "lanes. City data show cycling trips on the corridor rose 31 percent while crashes "
             "involving cyclists fell from 22 to 14 over the first year. Two council members "
             "opposed the extension, citing complaints from delivery businesses about lost loading "
             "space. Staff will report back in six months with a plan for additional loading zones."},
    {"id": "s2",
     "text": "Northwind Labs said its third-quarter revenue reached $412 million, up 9 percent from "
             "a year earlier, driven by its cloud storage unit. Operating margin narrowed to 14 "
             "percent from 16 percent because of higher data-center costs. The company kept its "
             "full-year outlook unchanged and announced a $150 million share buyback. Its chief "
             "executive said the firm would slow hiring for the rest of the year but continue "
             "investing in two new data centers scheduled to open in 2027."},
    {"id": "s3",
     "text": "Researchers tracked 1,200 adults for five years to study sleep and memory. "
             "Participants who slept between seven and eight hours a night scored highest on "
             "recall tests, while those sleeping under six hours scored about 12 percent lower. "
             "Sleeping more than nine hours was also linked to slightly lower scores, though the "
             "authors caution that illness may explain part of that effect. The study was "
             "observational, so it cannot show that sleep length causes the differences."},
]

EXTRACT = [
    {"id": "e1", "days": 30,
     "text": "1. Term. This Agreement begins on the Effective Date and continues month to month. "
             "2. Termination. Either party may terminate this Agreement by giving the other party "
             "30 days' written notice. 3. Fees. Fees are payable monthly in advance."},
    {"id": "e2", "days": 60,
     "text": "Section 9.2 Termination for Convenience. The Customer may terminate the Services "
             "for convenience upon sixty (60) days prior written notice to the Provider. Section "
             "9.3 Effect of Termination. Upon termination, all unpaid fees become due within 15 "
             "days of the invoice date."},
    {"id": "e3", "days": 90,
     "text": "The Supplier shall respond to support tickets within 10 business days and shall "
             "issue invoices no later than 5 days after month end. Either party may end this "
             "agreement for any reason by providing 90 days advance written notice, provided "
             "that no notice may be given during the first 12 months of the term."},
]
