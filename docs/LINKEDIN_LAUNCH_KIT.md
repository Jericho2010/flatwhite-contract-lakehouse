# LinkedIn launch kit

A small, useful carousel should teach one idea per panel and leave room for
the reader to recognize their own data problems. Pair the six finished
infographics with the available Archify diagrams, and keep labels readable
on a phone. The live evidence below is verified; the finished Wave 4D
walkthrough is available as the flagship attachment.

## Verified live proof

One Databricks Serverless run completed all 4/4 orchestrator tasks, including
the notebook-to-wheel audit. It landed 384 live Open-Meteo rows; quarantined
all three POS poison pills and `FRG-BAD-001` (-99.9°C); surfaced Auckland's
valid `FRG-ALERT-001` (+9.4°C) in the Gold cold-chain alerts; and returned the
masked Silver sample `ar***@kiwi-coffee.example`. The pure-Spark ODCS audit
passed 109/109 checks with zero failures and zero DuckDB. These are one-run
results; cite the public-safe `LIVE_VERIFICATION_RECEIPT.json` rather than
extrapolating them to every deployment.

## Flagship video attachment

Attach the finished [65-second walkthrough MP4](media/flatwhite_lakehouse_walkthrough.mp4)
alongside the six-panel infographic carousel. It combines animated LinkML
and quarantine explainers with moving Databricks Job and Lakeflow Pipeline
DAGs, Genie, and the live Barista Cockpit Native App. The [animated preview
GIF](media/flatwhite_lakehouse_preview.gif) is available for a quick look.

## Six-panel carousel storyboard

| Panel | Headline | What the image should teach | Infographic | Suggested caption |
|---|---|---|---|---|
| 1. The everyday domain | **A coffee shop is a data system too** | Introduce the fictional cafe chain, its orders, fridge readings, loyalty changes, and weather. | [`kowhai_hero_banner.png`](infographics/kowhai_hero_banner.png) | “I wanted a data-contract example that didn't require knowing container shipping.” |
| 2. The source of meaning | **One YAML, shared rules** | Show the LinkML model compiling into ODCS, Silver checks, Unity Catalog governance, and Pydantic. | [`linkml_mechanics_explained.png`](infographics/linkml_mechanics_explained.png) | “The useful part isn't magic code generation; it's having one definition to review.” |
| 3. Keep the receipt | **Bronze remembers what arrived** | Trace the original event and the decision made at Silver without erasing its source evidence. | [`glass_box_yaml_trace.png`](infographics/glass_box_yaml_trace.png) | “Don't erase the evidence before you know what happened.” |
| 4. Two temperatures, two stories | **-99.9°C is impossible; +9.4°C is alarming** | Show -99.9°C routed to Silver quarantine and +9.4°C passing the -15°C to +40°C physical range before raising a Gold alert. | [`sensor_glitch_vs_warm_milk.png`](infographics/sensor_glitch_vs_warm_milk.png) | “A valid reading can still be bad news.” |
| 5. Learn, then ship | **Notebook exploration → tested wheel** | Show a notebook sketch becoming a tested Python package/wheel deployed through DABs. | [`notebooks_to_wheels_dab.png`](infographics/notebooks_to_wheels_dab.png) | “The notebook helped me think; the wheel made the repeatable part deployable.” |
| 6. Ask better questions | **Can you trace a rule end to end?** | Close with the platform overview: governed data, measures, Genie, and the operator view. | [`pure_databricks_one_pager.png`](infographics/pure_databricks_one_pager.png) | “What's the first real-world example that made data quality click for you?” |

Use the visual system consistently: warm cafe colors, generous whitespace,
plain labels, and one main point per panel. Avoid dense architecture diagrams
in the carousel; link to the full architecture walkthrough for implementation
detail.

## Follow-up learning post 1: why Bronze should not reject

**Opening:** “If a fridge sensor reports -99.9°C, should the data pipeline
throw the row away?”

Explain that Bronze preserves the received event, while Silver applies the
physical contract and records a quarantine reason. Mention the replay and
debugging benefit: a team can correct upstream behavior or update a rule
without losing what the source originally sent.

End with a question: “Where in your pipelines do you need to preserve the
original evidence before applying business rules?”

## Follow-up learning post 2: valid is not the same as safe

**Opening:** “A temperature of +9.4°C can be valid data and still be a
serious alert.”

Explain the two checks: the physical range catches impossible readings such
as -99.9°C; a separate food-safety rule notices a plausible but too-warm
fridge. Keep the example grounded in the cafe story, and be clear that the
numbers describe this teaching model rather than universal food-safety
guidance.

End with a question: “What value in your domain is technically valid but
still deserves a human's attention?”

## Comment links template

Use real URLs only after the repository and assets are published. Do not leave
angle-bracket placeholders in a public comment.

```text
Repo and learning guide: <repository URL>
Architecture walkthrough: <architecture document URL>
Deployment guide: <deployment guide URL>
Carousel / infographic assets: <published assets URL>
Live evidence: <link to the public-safe receipt or remove this line>
```

## Publishing checklist

- Check every technical claim against the current implementation.
- Keep synthetic cafe data distinct from live Open-Meteo weather.
- Use the verified live proof above; do not inflate one-run results into a
  guarantee for every workspace.
- Include the finished Wave 4D walkthrough as the flagship video attachment.
- Add published URLs; do not imply an unpublished placeholder is a working
  link.
- Invite learning and corrections, not just likes or stars.
