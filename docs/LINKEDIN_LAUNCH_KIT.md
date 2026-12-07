# LinkedIn launch kit

A small, useful carousel should teach one idea per panel and leave room for
the reader to recognize their own data problems. These six infographic
briefs are intended for `docs/infographics/` and can be adapted into the
planned Archify diagrams under `docs/diagrams/`. Keep labels readable on a
phone and do not imply that planned assets or live checks already exist.

## Six-panel carousel storyboard

| Panel | Headline | What the image should teach | Suggested caption |
|---|---|---|---|
| 1. The everyday domain | **A coffee shop is a data system too** | A friendly neighborhood cafe with orders, fridges, stock, and weather flowing into one simple picture. Introduce Kōwhai Coffee Co. and the fictional/synthetic nature of the feeds. | “I wanted a data-contract example that didn't require knowing container shipping.” |
| 2. The source of meaning | **One YAML, shared rules** | A readable LinkML model at the center, with four labeled outputs: ODCS contract, Spark Silver checks, Unity Catalog governance, and Pydantic models. Make clear this is a build-time compiler, not a Spark runtime engine. | “The useful part isn't magic code generation; it's having one definition to review.” |
| 3. Keep the receipt | **Bronze remembers what arrived** | Show an incoming sensor event copied faithfully into Bronze, before the quality decision. Avoid portraying Bronze as a garbage bin or as a place where bad records disappear. | “Don't erase the evidence before you know what happened.” |
| 4. Two temperatures, two stories | **-99.9°C is impossible; +9.4°C is alarming** | Split visual: -99.9°C routes to Silver Quarantine; +9.4°C passes the physical range into Silver and raises a Gold food-safety alert. Use the specified -15°C to +40°C physical range. | “A valid reading can still be bad news.” |
| 5. Learn, then ship | **Notebook exploration → tested wheel** | Show a notebook sketch becoming a tested Python package/wheel deployed through DABs. Keep it as a progression rather than an anti-notebook message. | “The notebook helped me think; the wheel made the repeatable part deployable.” |
| 6. Ask better questions | **Can you trace a rule end to end?** | Show a governed path from contract to Silver to Gold to Genie/Barista Cockpit, with a visible audit ledger and a question mark for the reader. | “What's the first real-world example that made data quality click for you?” |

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
Live workspace checks: <verified results URL or remove this line>
```

## Publishing checklist

- Check every technical claim against the current implementation.
- Keep synthetic cafe data distinct from live Open-Meteo weather.
- Replace `[LIVE_CHECKS_PASSED]` only with evidence from completed live checks.
- Add published URLs; do not imply an unpublished placeholder is a working
  link.
- Invite learning and corrections, not just likes or stars.
