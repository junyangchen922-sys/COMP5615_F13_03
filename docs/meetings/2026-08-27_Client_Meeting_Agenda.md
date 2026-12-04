# Client Meeting Agenda — System Demonstration, Project Inputs and Resource Decisions

**Project:** Depth-Disambiguated Fingerspelling Synthesis  
**Client:** See Me Please  
**Date:** 27 August 2026  
**Proposed duration:** 60 minutes  
**Venue:** [To be confirmed]  
**Chair:** [Name]  
**Presenters:** [Names and sections]  
**Minute taker:** [Name]

## Meeting objectives

1. Demonstrate the current working static-image-to-Schema-3.0 pipeline and Viewer.
2. Explain the practical difference between the MediaPipe and HaMeR approaches.
3. Present cost-controlled options for HaMeR GPU use and additional Codex usage.
4. Confirm the delivery date, owner and access method for the client dataset.
5. Agree on a revised scope or expectation if the dataset cannot be supplied soon.
6. Obtain decisions on the proposed GPU and AI-tool expenditure limits.

## Decisions requested from the client

- Which technical option should the team use for the next prototype: MediaPipe only, controlled HaMeR evaluation, or higher-throughput HaMeR processing?
- Is the project strictly a non-commercial university research prototype, or might the outputs be used commercially?
- Who will deliver the formal dataset, through which secure channel, and by what date?
- If the dataset is not available by the agreed date, which scope-reduction option should be adopted?
- Will the company approve a capped GPU budget?
- Will the company approve a capped Codex budget for the team member who has exhausted the included weekly allowance?

---

# Part 1 — Presentation

**Proposed duration:** 30 minutes

## 1.1 Project status and purpose of the demonstration — 3 minutes

**Presenter:** [Name]

- Restate the agreed project objective in one sentence.
- Explain that the current demonstration uses repository fixtures/local test images because the formal client dataset has not yet been supplied.
- Clearly separate completed engineering work from dataset-dependent training and evaluation.

**Key message:** The team has built and validated the technical foundation, but cannot begin representative training or client-data evaluation without the formal dataset.

## 1.2 Live system demonstration — 10 minutes

**Presenter:** [Name]

Demonstrate the following path:

```text
Input image
  -> MediaPipe Hand + MediaPipe Pose
  -> optional HaMeR hand reconstruction
  -> signer-centred Schema 3.0
  -> body.json + left_hand.json + right_hand.json
  -> validation
  -> Schema 3 Viewer
```

Suggested demonstration sequence:

1. Show the input image or committed fixture.
2. Show the generated Body, left-Hand and right-Hand files.
3. Explain the fixed 50-point representation: 8 Body + 21 left Hand + 21 right Hand.
4. Open the sample in Schema 3 Viewer.
5. Show the signer-centred coordinate system and detected/default component status.
6. Show how invalid or incomplete samples are rejected with a structured error.

**Fallback:** Keep a validated fixture, screenshots and a short prerecorded demonstration available in case the live environment fails.

## 1.3 MediaPipe versus HaMeR — 7 minutes

**Presenter:** [Name]

| Dimension | MediaPipe | HaMeR hybrid route |
| --- | --- | --- |
| Main output | 21 hand landmarks with image/world estimates | Detailed transformer/MANO-based 3D hand shape |
| Current project use | Default hand backend plus required Body Pose | Optional hand-shape backend; Body still comes from MediaPipe Pose |
| Detection dependency | Direct MediaPipe Hand detection | Still uses MediaPipe for hand boxes, handedness and metric reference |
| Hardware | Can run locally; GPU not mandatory for the baseline | GPU strongly preferred for practical iteration speed |
| Setup | Relatively small and reproducible | Separate Python/CUDA environment, checkpoint and MANO asset |
| Strength | Low cost, fast integration, stable 21-point topology | Potentially better finger-depth and detailed 3D shape recovery |
| Limitation | Approximate depth can struggle with occlusion and ambiguous finger overlap | More setup, compute, licensing and maintenance overhead |
| Best current role | Baseline and fallback | Controlled comparison for depth-ambiguous cases |

**Important clarification:** The current HaMeR route is not independent of MediaPipe. It uses MediaPipe for detection and scale reference, HaMeR for the hand shape, and MediaPipe Pose for the body coordinate frame.

## 1.4 HaMeR cost and ongoing expenditure — 5 minutes

**Presenter:** [Name]

### Cost assumptions

- Currency conversion used for discussion: **US$1 ≈ A$1.40**, based on the RBA rate of AUD/USD 0.7150 on 25 August 2026.
- HaMeR code/checkpoint access has no identified purchase fee for this research prototype.
- HaMeR requires the MANO model. MANO is free for non-commercial research/education under its licence; commercial use requires separate permission and a non-public quotation.
- Cloud GPU prices below are indicative on-demand prices and may vary with availability, region and tax.
- Instances must be terminated when not in use; an idle running instance continues to incur charges.

### Indicative single-GPU compute rates

| GPU candidate | Published USD/hour | Approx. AUD/hour | 20 hours | 50 hours | 100 hours | Suggested use |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Quadro RTX 6000, 24 GB | US$0.69 | A$0.97 | A$19 | A$48 | A$97 | Cheapest smoke-test option; compatibility must be confirmed |
| A6000, 48 GB | US$1.09 | A$1.53 | A$31 | A$76 | A$153 | Recommended controlled HaMeR prototype option |
| A10, 24 GB | US$1.29 | A$1.81 | A$36 | A$90 | A$181 | Alternative when A6000 is unavailable |
| A100, 40 GB | US$1.99 | A$2.79 | A$56 | A$139 | A$279 | Higher throughput; probably unnecessary before formal data arrives |
| H100 PCIe, 80 GB | US$3.29 | A$4.61 | A$92 | A$230 | A$461 | Not recommended for the current prototype |

Add a **10–20% contingency** for tax, setup retries and accidentally idle runtime. Persistent storage, if enabled, is a separate ongoing cost.

## 1.5 Cost options for client selection — 5 minutes

| Option | New GPU budget | Codex budget | What the team can deliver | Trade-off |
| --- | ---: | ---: | --- | --- |
| A — No additional expenditure | A$0 | A$0 | Continue MediaPipe, Schema 3 and Viewer engineering with current allowances | HaMeR comparison and AI-assisted development may be delayed; expectations may need to be reduced |
| B — Controlled prototype **(recommended)** | Up to A$100 one-off | A$100 one-off for the blocked member | Approximately 50 A6000 GPU hours plus one week of additional Codex capacity | Requires a spending cap, usage evidence and instance shutdown discipline |
| C — Extended technical evaluation | Up to A$300 | A$200 | Approximately 100 A100 hours or a longer A6000 evaluation plus heavier Codex use | Higher cost before client data is available; currently difficult to justify |
| D — Company-managed resources | Company GPU/account | Company-managed AI account/API budget | Central billing, access control and reusable infrastructure | Requires company account setup, permissions and data-governance review |

**Team recommendation:** Approve Option B with a combined initial ceiling of **A$200**, then review actual usage before approving further expenditure. Do not reserve H100/A100 capacity before a smaller HaMeR smoke test proves it is necessary.

---

# Part 2 — Questions and decisions

**Proposed duration:** 25 minutes

## 2.1 Formal dataset, schedule and expectation management — 12 minutes

**Lead:** [Name]

### Dataset delivery

1. Who is the named owner responsible for releasing the formal dataset?
2. What exact date can the team expect access?
3. Through which secure channel will it be delivered?
4. What files will be included: images, videos, labels, language/symbol metadata, signer metadata and existing train/test splits?
5. Are consent, privacy, licence and permitted-use records included?
6. Is the team allowed to copy the data to university machines or cloud GPU storage?
7. Who should the team contact when a label or sample is unclear?

### Schedule impact

Use neutral but explicit wording:

> The team has completed the interface, validation and Viewer foundation using fixtures. Formal training, representative evaluation and client-specific acceptance testing cannot start until the dataset is available. A further delay will reduce the remaining implementation and validation time, so we need either a confirmed delivery date or an agreed scope adjustment.

Ask the client to select a fallback if the dataset is not delivered by **[proposed deadline]**:

| Fallback | Revised outcome |
| --- | --- |
| 1 — Fixture-based engineering prototype | Demonstrate the pipeline and Viewer architecture without claiming client-data accuracy |
| 2 — Reduced evaluation scope | Limit the prototype to a small number of agreed static letters/cases supplied manually |
| 3 — Defer recognition evidence | Deliver pose extraction, Schema, Viewer and QA foundations; move formal training/accuracy evaluation outside the current milestone |
| 4 — Client-provided sample pack | Client supplies a small approved subset immediately while the full dataset is prepared |

### Decision to record

- Dataset owner: [Decision]
- Delivery channel: [Decision]
- Delivery deadline: [Decision]
- Agreed fallback and trigger date: [Decision]
- Revised acceptance criteria, if applicable: [Decision]

## 2.2 Codex AI usage and GPU funding — 10 minutes

**Lead:** [Name]

### Codex funding context

- One team member has exhausted the included Codex allowance for the current week.
- Additional usage should be treated as a capped project expense, not an unlimited personal reimbursement.
- Actual Codex cost depends on the selected model and the mix of input, cached input and output tokens.

For budgeting only, using current GPT-5.6-sol API-equivalent rates and assuming half of input is cached:

| Illustrative weekly usage | Approx. USD | Approx. AUD |
| --- | ---: | ---: |
| Moderate: 5M input + 1M output tokens | US$22 | A$31 |
| Heavy: 15M input + 3M output tokens | US$66 | A$92 |
| Very heavy: 30M input + 6M output tokens | US$131 | A$184 |

These are planning estimates, not a quote for the member's ChatGPT/Codex account. Before reimbursement, capture the account's Codex Usage Dashboard, available credit purchase option and receipt.

### Recommended Codex request

- Approve **A$100 one-off** for the currently blocked member.
- Require a usage screenshot/receipt and a short description of project work completed.
- Review after one week; do not enable unrestricted automatic top-up.
- If several members repeatedly exhaust allowances, move to a company-managed account or API project with per-user limits instead of repeated personal reimbursements.

### Questions for the client

1. Can the company approve the recommended initial A$200 combined ceiling: A$100 GPU + A$100 Codex?
2. Should payment use reimbursement, a company card, or a company-managed cloud/OpenAI account?
3. Who is authorised to approve spending beyond the initial ceiling?
4. What receipts and usage reporting are required?
5. May client data be processed with cloud GPU or AI services, or must it remain local?
6. Does the company require a specific vendor, region, data-retention setting or security agreement?
7. Is the intended project use non-commercial research only, or should the team investigate a commercial MANO licence now?

### Decision to record

- GPU budget cap: [Decision]
- Codex budget cap: [Decision]
- Payment/account owner: [Decision]
- Approved vendors and data-handling limits: [Decision]
- Commercial/non-commercial licence classification: [Decision]

## 2.3 Final clarifications — 3 minutes

- Confirm the client's preferred next demonstration outcome.
- Confirm who can approve technical scope changes between meetings.
- Invite any additional client constraints or priorities.

---

# Close and action confirmation

**Proposed duration:** 5 minutes

Read back every decision and assign an owner and due date.

| Action | Owner | Due date | Evidence/Deliverable |
| --- | --- | --- | --- |
| Deliver formal dataset or approved sample pack | [Client owner] | [Date] | Secure access confirmed |
| Confirm data licence, consent and cloud-processing permission | [Client owner] | [Date] | Written confirmation |
| Complete Windows MediaPipe/Viewer demonstration record | [Team owner] | [Date] | Commands, screenshots and output sample |
| Run controlled HaMeR smoke test if budget approved | [Team owner] | [Date] | Runtime, GPU-hours, output and issues |
| Purchase/reimburse Codex capacity if approved | [Owner] | [Date] | Receipt and capped usage record |
| Update scope and acceptance criteria if dataset deadline is missed | [Client + team] | [Date] | Written revised scope |

## Cost-reference notes

- OpenAI API model prices are token-based; the current official pricing page lists GPT-5.6-sol standard rates of US$2.50/M input, US$0.25/M cached input and US$15/M output tokens: <https://platform.openai.com/pricing>.
- Lambda's current on-demand price page lists the single-GPU rates used above: <https://lambda.ai/pricing>.
- Lambda states that on-demand instances are billed while running, in one-minute increments, until terminated: <https://docs.lambda.ai/public-cloud/billing/>.
- The RBA reported AUD/USD 0.7150 on 25 August 2026, approximately US$1 = A$1.40: <https://www.rba.gov.au/statistics/frequency/exchange-rates.html>.
- MANO is free for non-commercial research/education, while commercial use requires separate permission: <https://mano.is.tue.mpg.de/license.html>.

All prices are indicative and should be confirmed in the selected account immediately before purchase.
