# LinkedIn post — what a fridge taught me about data

```text
Imagine opening a cafe's morning fridge report.

One thermometer says -99.9°C. Another says +9.4°C.

The first is probably a broken probe. The second could mean the milk got too
warm overnight. If the computer throws both readings away as “bad,” it hides
the real problem. If it trusts both without checking, one impossible number
can distort every average.

I wanted to understand how a data system could tell those stories apart, so
I built a small experiment around Kōwhai Coffee Co., a fictional chain of
four cafes, with orders, fridge readings, loyalty records, and live weather
from Open-Meteo.

The idea is a data contract: a clear, testable promise about what information
should look like and which values are believable. It should keep broken
numbers from quietly changing a report without hiding a real warning.

The part that finally clicked was LinkML. Think of it as one readable
rulebook kept in Git. Write the business meaning once, then turn it into the
different checks, table descriptions, privacy protections, and Python models
the project needs. It isn't another service watching every row; it helps
people and tools share the same rules.

I pictured the data as a three-station kitchen:

- The receiving dock (**Bronze**) keeps every record that arrived.
- The rulebook gate (**Silver**) checks each one. The -99.9°C probe goes to
  quarantine with its reason; the +9.4°C reading passes because it is
  physically possible.
- The serving counter (**Gold**) shows trusted numbers and raises an alert
  for the warm milk.

That small distinction felt obvious once I could see it: a value can be
believable and still be worrying.

The live run made the idea concrete. All 4/4 automated tasks completed,
including the notebook-to-Python-wheel check; 384 live weather rows arrived;
all three unusual orders and the -99.9°C probe were quarantined; and the
Auckland +9.4°C reading appeared as a real fridge alert. The privacy mask
showed `ar***@kiwi-coffee.example`, and all 109 data-contract checks passed
with no failures.

The Barista Cockpit is live too: I can see the cafe measures, inspect why a
row was set aside, and ask Genie a question in everyday language. I was
surprised how much clearer the whole system felt once I could follow one
ordinary fridge reading all the way through it.

This is a learning experiment, not a finished recipe for every data team.
What everyday example first made a technical idea click for you?

#DataContracts #LinkML #Databricks #DataEngineering #LearningInPublic
```

The numbers above are from one verified run, not a promise about every
deployment. The cafe feeds are synthetic; the weather rows came from
Open-Meteo. The 65-second walkthrough is available in
`docs/media/flatwhite_lakehouse_walkthrough.mp4`.
