# LinkedIn post — learning LinkML over a flat white

Draft for the project launch. Replace `[LIVE_CHECKS_PASSED]` only after the
live workspace checks described in `docs/DEPLOYMENT_GUIDE.md` have actually
passed. Until then, leave the marker in place or remove that sentence.

```text
I think my last data-contract post was too dense.

It was about maritime shipping standards. Interesting to me, maybe — but if
you don't work with container logistics, it asked you to climb quite a hill
before the example meant anything.

And if I'm honest, I also hadn't fully clicked with LinkML's mechanics
myself. I could repeat the architecture words. I wanted to understand what
actually happens between “we wrote a model” and “the lakehouse behaves
differently.”

So I stripped the example back to something almost everyone recognizes:
running a neighborhood coffee chain. I made a tiny learning lakehouse for
Kōwhai Coffee Co. — “The Flat White Lakehouse” — with three synthetic cafe
feeds and live, open-source weather from Open-Meteo, all on Databricks.

The moment it clicked for me was a milk fridge.

A probe reports -99.9°C. Maybe it was unplugged. Our model says a physical
fridge reading should be between -15°C and +40°C, so that impossible reading
stays in Bronze as a record of what arrived, then gets routed to Silver
Quarantine. It doesn't poison the average.

But an Auckland fridge at +9.4°C? That is physically plausible. It passes
Silver — and triggers a real cold-chain alert in Gold. That's the difference
between “this value can't be true” and “this may be a real food-safety
problem.” I finally understood why valid data and good news aren't the same
thing.

Then I could see what the LinkML YAML was buying us. One plain-language
definition can be compiled into an ODCS contract, Spark Silver expectations,
Unity Catalog comments and PII masks, and Python validation models. LinkML
isn't sitting inside Spark at runtime; it gives the build a shared source of
meaning.

I also learned a few things the slightly embarrassing, useful way:
- Bronze shouldn't reject bad data. If we erase the evidence at the door, we
  can't explain or replay it.
- I removed the DuckDB shim idea. If the check is for Spark data, let Spark
  do the check.
- My exploratory notebooks helped me understand the problem; turning the
  durable bits into a tested Python wheel and deploying it with DABs is what
  makes the work repeatable.

This is a learning experiment, not a polished product announcement. The
rough edges are part of why I wanted to share it.

[LIVE_CHECKS_PASSED]

If you want to follow along, the repo has the learning guide, architecture,
and deployment notes. I’d especially love to hear what example first made
data contracts feel concrete to you.

#LinkML #DataContracts #Databricks #DataEngineering #LearningInPublic
```

## Evidence note

Do not replace `[LIVE_CHECKS_PASSED]` with a claim until Wave 3 has run and
verified the live Databricks checks. Do not invent row counts, pass rates,
deployment times, or workspace results. The weather source is Open-Meteo;
the cafe feeds are synthetic.
