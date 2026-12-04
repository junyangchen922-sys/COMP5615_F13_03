# Initial Plan - Depth-Disambiguated Fingerspelling Synthesis

## Project Information

| Item | Details |
|---|---|
| Client | See Me Please |
| Project | Depth-Disambiguated Fingerspelling Synthesis |
| Repository | [COMP5615_F13_03](https://github.com/Kejia-Cao/COMP5615_F13_03) |
| Development Methodology | Extreme Programming (XP) |
| Planned Duration | 10 one-week iterations |
| Current Iteration | Week 1 (10-16 August 2026) - client discovery and joint planning |
| Prototype Milestone | Week 8 (target: 28 September-4 October 2026) |
| Initial MVP Scope | One fingerspelling language, initially ASL unless reprioritised by the client |
| Reference | COMP5615 Fingerspelling Asset Pipeline Development Manual v1.1 |
| Plan Status | Initial living plan; reviewed after every iteration |

## 1. Objectives

### 1.1 Project Goal

The project will develop an open, reproducible pipeline that converts real fingerspelling video into validated 3D hand poses and then produces standardised fingerspelling images, short videos, metadata, quality reports, and reusable demonstration assets.

The project uses 3D pose as a shared intermediate representation in three places:

1. **Video to letter:** recover finger depth relationships, palm orientation, and motion trajectories that may be ambiguous in a single 2D view.
2. **Letter to asset:** constrain rendering and generation with an approved canonical 3D pose instead of allowing an image model to invent the hand shape.
3. **Quality assurance:** map a generated image or video back into pose space and compare it with the corresponding canonical pose or trajectory.

The current interactive 3D hand viewer will support the canonical-pose, visualisation, validation, and demonstration parts of this wider pipeline.

### 1.2 Core Objectives

The team will:

1. Build at least one reproducible end-to-end path from source video to a reviewed fingerspelling asset.
2. Define and freeze a shared versioned interface for 2D landmarks, 3D landmarks, confidence, coordinate systems, source tracking, and review status.
3. Establish a video and metadata pipeline with explicit quality checks and signer-independent dataset splits.
4. Compare practical 2D and 3D hand-pose baselines, using pretrained models rather than training a large foundation model from scratch.
5. Evaluate whether 3D and temporal information improve letter recognition or clarify important failure conditions.
6. Build a machine-readable canonical pose library for static letters and complete trajectories for dynamic letters such as J and Z.
7. Generate deterministic PNG assets and short videos from canonical poses before considering optional AI styling.
8. Implement automatic quality checks for file integrity, 2D geometry, 3D structure, dynamic trajectories, and semantic uncertainty.
9. Preserve traceability from source video through pose, recognition, rendering, QA, and human review.
10. Deliver an accessible demonstration, reusable assets, tests, documentation, and evidence of each member's contribution.
11. Deliver a stable, demonstrable prototype for a formal milestone discussion with the client company in Week 8.
12. Begin the project with a joint Week 1 planning milestone with See Me Please, using the client's priorities and constraints to confirm the MVP backlog.

### 1.3 Scope

#### In Scope for the MVP

- One fingerspelling language completed as an end-to-end MVP.
- Video preprocessing, segmentation, metadata, and quality reporting.
- 2D landmark extraction and at least one practical 3D reconstruction baseline.
- Static and, where applicable, temporal letter-recognition baselines.
- A versioned canonical 3D pose library.
- At least one static letter, one dynamic letter, and one depth-ambiguity case in the complete pipeline.
- Deterministic image and short-video generation.
- Automated QA, risk reporting, and a human review state.
- An integrated demonstration and reusable component assets.
- Reproducible configuration, testing, experiment records, and user documentation.

#### Out of Scope or Optional Extensions

- Training a large 3D hand foundation model from scratch.
- General continuous sign-language translation.
- Completing five sign languages at production quality during the MVP.
- Treating an automated model as a replacement for a signer or Deaf language consultant.
- Unconstrained generative AI deciding the hand shape.
- A complete non-visual experience for blind users.
- SVG conversion and AI styling before the deterministic baseline and QA loop are stable.

### 1.4 Research Questions

| ID | Research Question |
|---|---|
| RQ1 | Does adding 3D pose and temporal information reduce letter confusion caused by a two-dimensional view? |
| RQ2 | Does constraining asset generation with a canonical 3D pose reduce errors in finger count, joint relationships, crossings, and palm orientation? |
| RQ3 | Can the difference between a generated asset's recovered pose and its canonical 3D pose provide a useful automatic QA signal? |
| RQ4 | For dynamic letters, which static representation is most understandable: arrows, trajectories, ghosted poses, or multiple keyframes? |

### 1.5 Success Criteria

The project will be considered successful when:

- at least one sample passes through a reproducible end-to-end pipeline rather than a collection of disconnected notebooks;
- the Week 1 client discussion produces an agreed problem statement, provisional MVP scope, prioritised needs, communication process, and recorded actions;
- the 3D intermediate representation provides measurable value in recognition or QA, or its failure conditions are clearly demonstrated;
- every released asset can be traced to its source video, pose version, generation version, QA result, and human review status;
- a stable prototype can be demonstrated to the client company in Week 8, with decisions and feedback recorded for the final iterations;
- high-risk assets are prevented from entering the approved release directory;
- the final system distinguishes approved assets from drafts, experiments, and caches;
- all six members provide independent code, experiments, tests, documentation, pull requests, and a demonstrable result; and
- the team reports limitations honestly, including that monocular 3D estimation is not equivalent to true depth measurement.

## 2. Roles Allocation

XP roles are coordination responsibilities, not exclusive ownership boundaries. All members participate in coding, testing, planning, review, and documentation under collective code ownership. The module allocation follows the six-member parallel structure in the development manual.

| No. | Student Name | Student ID | Unikey | XP Role | Primary Technical Responsibility |
|---:|---|---:|---|---|---|
| 1 | Kejia Cao | 560023062 | kcao0888 | Manager | M1 Data pipeline and evaluation: source data, metadata, preprocessing, dataset splits, quality reports, golden set, and depth-ambiguity benchmark. |
| 2 | Kaiyi Cao | 5500576310 | kcao0484 | Tracker | M2/M3 2D and 3D pose: landmark extraction, reconstruction, confidence, temporal smoothing, reprojection, kinematic checks, and failure analysis. |
| 3 | Yushu Lu | 560281259 | luyulu0417 | Customer Liaison | M4 Letter recognition: 2D/3D baselines, static or temporal classification, confidence, ablation studies, confusion analysis, and client requirement clarification. |
| 4 | Donghai Yin | 550311401 | dyin0588 | Programmer | M5 Canonical pose library: standard poses, coordinate normalisation, pose editing, variants, dynamic trajectories, versioning, review records, and the 3D pose viewer. |
| 5 | Junyang Chen | 550633565 | jche0043 | Tester | M6 Asset generation: deterministic rendering, camera and style specifications, batch PNG/video output, generation parameters, optional controlled styling, and generation tests. |
| 6 | Yueyi Song | 550485610 | yson0655 | Doomsayer | M7 QA, integration, and demo: interface tests, geometry and trajectory comparison, risk scoring, review queue, accessibility checks, integration tests, and the demonstration system. |

### 2.1 Role-Specific XP Responsibilities

- **Manager:** organises planning, reviews resource and schedule risks, and records team decisions without assigning technical work unilaterally.
- **Tracker:** maintains the iteration board, records accepted stories and measured velocity, and exposes differences between planned and actual progress.
- **Customer Liaison:** converts client needs into prioritised user stories and acceptance tests, obtains answers, and coordinates iteration acceptance.
- **Programmer:** helps break stories into small engineering tasks, supports pair programming, and protects simple design and coding standards.
- **Tester:** coordinates test-first work, regression testing, failure reproduction, and evidence for story acceptance.
- **Doomsayer:** actively challenges assumptions, identifies hidden failure modes, and ensures that high-risk work is investigated early.

### 2.2 Review Pairing

| Author | Primary Reviewer | Interface Reason |
|---|---|---|
| Member 1 | Member 2 | Ensure that processed data can be consumed by the pose pipeline. |
| Member 2 | Member 3 | Ensure that 3D outputs are suitable for recognition experiments. |
| Member 3 | Member 4 | Keep letter, variant, handedness, and pose definitions consistent. |
| Member 4 | Member 5 | Ensure that canonical poses can drive deterministic generation. |
| Member 5 | Member 6 | Ensure that assets and metadata can enter QA safely. |
| Member 6 | Member 1 | Close the loop between integration, traceability, and release rules. |

## 3. Timeline and Schedule

The project will use one-week iterations. Week 1 is the current week, 10-16 August 2026. The dates below assume continuous weekly iterations and may be shifted if the teaching calendar contains a break. Every week must produce running code, test or experiment evidence, documented failures, and an updated plan.

| Week | Planned Dates | Team Focus | Member Outcomes | Integration or Decision Output |
|---:|---|---|---|---|
| 1 | 10-16 Aug 2026 | Client discovery and joint planning | Meet See Me Please to understand the business problem, users, existing workflow, available data, constraints, priorities, and prototype expectations. In parallel, M1 drafts metadata; M2 demonstrates the existing 3D skeleton baseline; M3-M5 prepare targeted technical options; M6 prepares the repository, planning board, and initial contract proposal. | **M0 Client Discovery and Joint Plan:** agreed problem statement, provisional MVP boundary, prioritised user needs, Week 8 prototype expectations, open questions, client communication process, action owners, and a documented decision log. The shared interface remains a draft until these decisions are confirmed. |
| 2 | 17-23 Aug 2026 | Interface freeze and independent minimum baselines | Convert the agreed client needs into acceptance criteria; freeze shared JSON v0.1; M1 performs video segmentation and statistics; M2 batch-processes 2D or approximate 3D poses; M3 trains a 2D landmark baseline; M4 creates 3-5 canonical poses; M5 renders example poses to PNG; M6 implements contract tests, baseline QA rules, and the demo shell. | **M1 Interface Freeze:** repository layout, model shortlist, licence notes, and a fixed sample contract package readable by all modules. Three paths can run with real or simulated inputs. |
| 3 | 24-30 Aug 2026 | Baseline evidence | M1 implements quality checks and data splits; M2 adds smoothing and confidence; M3 establishes a 3D landmark baseline; M4 builds normalisation and viewing tools; M5 compares camera and style options; M6 produces pose-difference scores and a test page. | **M2 Module Baseline:** every member has a runnable module and at least one quantitative or visual result. |
| 4 | 31 Aug-6 Sep 2026 | Model comparison and first integration | M1 creates a depth-ambiguity benchmark; M2 compares 3D approaches; M3 performs a fair 2D/3D comparison; M4 expands poses and variants; M5 adds batch rendering and parameter capture; M6 integrates the first system version. | **M3 First Integration:** the three paired paths are connected and blocking interface issues are recorded. |
| 5 | 7-13 Sep 2026 | Internal end-to-end MVP | M1 reports distributions and data errors; M2 validates reprojection; M3 produces a confusion matrix and error analysis; M4 prototypes J/Z trajectories; M5 renders dynamic trajectories; M6 demonstrates the full internal pipeline. | At least one sample moves from video to pose, recognition, canonical pose, asset, QA difference, and risk output. This is an internal risk-reduction build, not the client prototype. |
| 6 | 14-20 Sep 2026 | Prototype feature completion | M1 adds signers and difficult cases; M2 adds bone and joint constraints; M3 compares static and temporal inputs; M4 develops pose editing; M5 completes representative rendering; M6 calibrates QA thresholds and error classes. | All Must-have Week 8 prototype stories are feature-complete; optional experiments are deferred if they threaten integration. |
| 7 | 21-27 Sep 2026 | Prototype integration and rehearsal | M1 versions data and verifies reproduction; M2 packages the selected baseline; M3 finalises prototype recognition evidence; M4 prepares approved prototype poses; M5 prepares demonstration assets; M6 stabilises the integrated workflow. The whole team runs acceptance tests and rehearses the client demonstration. | **Prototype Readiness Gate:** no known demonstration blocker, documented fallback inputs, reproducible setup, agreed presenter sequence, known limitations, and client questions ready. |
| 8 | 28 Sep-4 Oct 2026 | Demonstrable prototype and client milestone | Demonstrate the integrated prototype to See Me Please. Show the source video, 2D/3D pose, predicted letter, canonical pose, generated asset, QA comparison, review status, and known limitations. Collect feedback on usability, language accuracy, priorities, risks, and final scope. | **M4 Client Prototype Milestone:** a stable end-to-end prototype is shown; client feedback, acceptance findings, requested changes, decisions, owners, and deferred items are formally recorded. |
| 9 | 5-11 Oct 2026 | Client feedback and system hardening | Reprioritise the backlog using Week 8 decisions; implement agreed high-value changes; complete module documentation and experiment reports; run regression and integration tests; resolve critical prototype findings. | Client feedback is converted into accepted stories or explicitly deferred items; a reproducible release candidate and draft final report are ready. |
| 10 | 12-18 Oct 2026 | Final acceptance and delivery | Each member performs a clean-environment reproduction check and delivers their module; the team completes the final demo, assets, QA records, documentation, and contribution evidence. | **M5 Final Delivery:** code, data specifications, models, assets, QA, demo, reports, review records, and responses to Week 8 client feedback satisfy the Definition of Done. |

### 3.1 Week 1 Client Discussion Plan

The first milestone is a joint planning discussion with See Me Please, not a technical solution presentation. The team will use the meeting to test its assumptions before freezing the interface or committing to the Week 8 prototype scope.

#### Questions for the Client

- Who are the primary users of the proposed assets and demonstration?
- What current problem or workflow should the project improve first?
- Which fingerspelling language, letters, and use cases have the highest priority?
- What does the client expect to see in the Week 8 prototype?
- Which source videos, labels, brand assets, examples, or domain contacts can the client provide?
- What language-review process and accessibility expectations must the team follow?
- Which output formats and platforms matter most: PNG, SVG, short video, website component, API, or another format?
- What constraints apply to privacy, consent, licences, commercial reuse, hosting, and external AI services?
- How often should the team communicate with the client, and who can approve scope and acceptance decisions?

#### Required Week 1 Outputs

- Client meeting agenda, attendees, notes, and decision log.
- Agreed problem statement and primary user groups.
- Provisional MVP scope and explicit out-of-scope items.
- Prioritised initial user stories and draft acceptance criteria.
- Week 8 prototype demonstration scenario and success indicators.
- Data, language-review, accessibility, licence, and deployment constraints.
- Named owners and due dates for unanswered questions and client-provided inputs.
- Agreed communication channel, meeting frequency, and approval contact.

### 3.2 Weekly Integration Rhythm

| Time | Activity | Required Output |
|---|---|---|
| Monday | Select individual goals, stories, engineering tasks, interface changes, and blockers. | GitHub issues with explicit acceptance conditions. |
| Wednesday | Review progress within each two-member parallel stream. | Intermediate demonstration, failure examples, and interface issues. |
| Friday | Submit individual pull requests, experiment results, tests, and documentation. | Verifiable evidence of individual work. |
| Before class reporting | Member 6 runs integration tests and the whole team reviews system status. | Weekly system table, demonstration evidence, unresolved risks, and the next plan. |

### 3.3 Schedule Control

- Only accepted stories count toward velocity.
- High-value and high-risk stories are scheduled early.
- A story that misses any acceptance criterion returns to the backlog.
- New urgent work must replace lower-value work if the iteration is already full.
- Breaking interface changes require whole-team approval; optional fields may be added without changing existing meaning.
- If scope must be reduced, reduce languages first, then letters; retain traceability and QA.
- Retain at least one static letter, one dynamic letter, and one depth-ambiguity case in the complete loop.
- Protect Week 8 as the client prototype milestone; non-essential experiments must not put the demonstrable end-to-end path at risk.

## 4. User Stories

The following initial backlog expresses the pipeline as user-visible or stakeholder-visible value. Story points are relative estimates and will be recalibrated after the first two iterations.

| ID | Priority | Points | User Story | Initial Acceptance Criteria |
|---|---:|---:|---|---|
| US-01 | Must | 5 | As a data engineer, I want to preprocess labelled source videos reproducibly so that every downstream sample has traceable metadata and a clear quality status. | The same configuration produces the same manifest; original videos remain read-only; rejected samples have recorded reasons; source hash, language, letter, signer, and licence fields are preserved. |
| US-02 | Must | 5 | As a pose engineer, I want to extract 2D hand landmarks with confidence values so that low-quality frames and handedness errors can be detected. | Each usable frame follows the shared joint order; confidence and handedness are saved; failures are logged; an overlay video or image can be generated. |
| US-03 | Must | 8 | As a researcher, I want a 3D hand-pose baseline with reprojection and confidence so that depth ambiguity and reconstruction failures can be evaluated. | A pretrained baseline runs locally; 3D joints use the frozen contract; reprojection output is produced; low-confidence cases are flagged; ordinary and depth-ambiguity subsets are reported separately. |
| US-04 | Must | 8 | As a researcher, I want comparable 2D and 3D letter-recognition baselines so that the value of 3D information can be measured fairly. | The same signer-independent split is used; accuracy, macro-F1, top-k, and confusion matrices are reported; at least one z-axis, temporal, or normalisation ablation is completed. |
| US-05 | Must | 8 | As a content specialist, I want a versioned canonical 3D pose for each MVP letter so that rendering and QA use an explicit language representation. | Every pose records source, language, letter, variant, handedness, coordinate system, pose version, confidence, and review status; unapproved poses are clearly marked. |
| US-06 | Must | 5 | As a content specialist, I want complete trajectories for dynamic letters so that their direction, order, and turning points are not lost in a single frame. | At least J or Z stores timestamps, start pose, full trajectory, end pose, and key transitions; the trajectory can be visualised and replayed. |
| US-07 | Must | 8 | As an asset producer, I want deterministic rendering from a canonical pose so that the same approved input produces the same PNG or short video. | Camera, material, background, size, naming, and random state are controlled; generation parameters are stored; failures cannot enter the approved directory. |
| US-08 | Should | 5 | As an asset producer, I want to compare an optional controlled AI style with deterministic rendering so that visual improvements can be evaluated without changing the hand shape. | The same canonical pose is used; model, prompt, seed, control input, and post-processing are recorded; outputs are blocked unless they pass QA and human review. |
| US-09 | Must | 8 | As a QA reviewer, I want generated assets compared with their canonical poses so that dangerous finger, depth, palm, and trajectory errors are detected before release. | File, 2D, 3D, trajectory, and semantic checks produce interpretable scores; artificial error cases are detected; high-risk results are blocked and sent for review. |
| US-10 | Must | 8 | As a client reviewer, I want an end-to-end demonstration so that I can inspect video, 2D/3D pose, predicted letter, canonical pose, generated asset, QA differences, and review status in one workflow. | Every stage displays its input, output, version, confidence, and failure message; at least one sample completes the full path; uncertain results are not presented as approved. |
| US-11 | Must | 5 | As a language reviewer, I want an explicit human approval workflow so that automatic QA does not replace fluent signer and Deaf linguistic review. | Reviewer, date, version, decision, and required changes are recorded; final assets require signer review and Deaf linguistic approval; revised assets receive a new version. |
| US-12 | Must | 3 | As a developer, I want a frozen sample contract package so that I can build and test my module before the real upstream module is complete. | Sample video, 2D landmarks, 3D landmarks, static canonical pose, dynamic trajectory, correct asset, incorrect asset, and expected QA result are available and versioned. |
| US-13 | Should | 5 | As a learner, I want accessible static and dynamic assets so that I can understand fingerspelling content under different motion and interaction needs. | Dynamic assets include a static alternative and motion explanation; the demo supports keyboard operation and reduced-motion behaviour; errors and statuses are understandable. |
| US-14 | Must | 3 | As a new contributor, I want reproducible setup and module instructions so that I can run the pipeline in a clean environment. | README and module documentation include installation, model-weight acquisition, commands, sample inputs, outputs, tests, licences, limitations, and known failure modes. |

## 5. Methodology

### 5.1 XP Planning Game

The customer liaison converts client needs into stories and acceptance tests. The client side decides value and priority. The development team estimates cost, identifies risk, and decides how much work fits the iteration. Selected stories are split into engineering tasks that should normally fit within one working day. Unknown technical work is investigated through time-boxed spikes.

### 5.2 Interface-First Parallel Development

The minimal 3D contract will be drafted during Week 1, checked against the client discussion, and frozen no later than the start of Week 2. Existing fields must not change meaning after the freeze; compatible optional fields may be added. All modules will support simulated inputs so that development does not wait for an unfinished upstream model.

The team will work through three paired streams:

| Stream | Members | Early Demonstration | Long-Term Result |
|---|---|---|---|
| A - Video and Pose | 1 + 2 | Upload one sample video and display 2D or approximate 3D landmarks. | Stable video-to-3D pipeline and benchmark. |
| B - Letter and Canonical Pose | 3 + 4 | Read sample 3D JSON, predict a letter, and display its canonical pose. | Evidence of 3D recognition value and a reviewed pose library. |
| C - Asset and Quality | 5 + 6 | Render a sample pose and compare a correct and deliberately incorrect asset. | Constrained generation, automatic QA, and reusable demonstration components. |

### 5.3 Baseline Before Optimisation

Each module must first provide a runnable minimum baseline. The project will prefer free, open, locally reproducible tools and pretrained models. Candidate tools include MediaPipe for 2D or approximate 3D landmarks, WiLoR or HaMeR for 3D comparison, MANO-compatible or project-owned skeleton formats for pose representation, and Blender or PyTorch3D for deterministic rendering. Model code, weights, data, API cost, and output licences will be assessed separately before adoption.

### 5.4 Test-First Development

New validation rules, mathematical transformations, and defect fixes should begin with a failing test or reproducible example. The team will use:

- unit tests for coordinate normalisation, joint order, metadata validation, and QA rules;
- contract tests to prove that all modules can read the shared sample package;
- integration tests for video-to-3D, letter-to-asset, and asset-to-QA paths;
- an end-to-end test covering the complete demonstration and traceability chain;
- regression tests for corrected failures; and
- human language validation for semantic correctness and understandability.

### 5.5 Small Releases and Continuous Integration

- Every one-week iteration ends with integrated, demonstrable software.
- One task maps to one issue and a short-lived branch.
- Pull requests describe input, output, execution steps, tests, metrics, and known limitations.
- The main branch must remain runnable; a broken main branch becomes the highest-priority problem.
- Large raw videos, model weights, and generated caches will not be committed; controlled storage and download instructions will be used.
- Experiment records will identify the commit, configuration, data version, model version, and result.

### 5.6 Pair Programming, Review, and Collective Ownership

Pair programming is preferred for high-risk model integration, coordinate transformations, geometry, QA rules, and major interface changes. Any member may modify any module, but significant changes require tests and review. The author-reviewer chain in Section 2.2 protects each adjacent module interface and prevents knowledge silos.

### 5.7 Simple Design, Refactoring, and YAGNI

The team will implement the simplest design that satisfies current stories. Optional AI styling, vector output, and large model experiments will not delay the deterministic end-to-end baseline. With tests passing, the team will remove duplication, clarify interfaces, improve naming, and reduce unnecessary coupling.

### 5.8 Sustainable Pace and Evidence-Based Reporting

The project will not depend on repeated overtime. Every weekly report must contain concrete evidence: code, pull requests, data, metrics, experiments, failure examples, documentation, or a live demonstration. Negative results are valid when the experiment, evidence, and limitation are clearly recorded.

## 6. Deliverables

| Deliverable | Content | Primary Owner | Target |
|---|---|---|---|
| Initial Plan and Backlog | Timeline, roles, objectives, user stories, XP method, deliverables, risks, and acceptance rules. | Whole team | Week 1 |
| Client Discovery Record | Meeting agenda and notes, problem statement, users, priorities, prototype expectations, decisions, open questions, actions, communication process, and approval contact. | Manager and Customer Liaison | Week 1 |
| Shared Interface v0.1 | Versioned schema for metadata, 2D/3D joints, confidence, coordinate systems, trajectories, sources, versions, and review status, confirmed against Week 1 client needs. | Members 1 and 6 with whole-team approval | End of Week 1 / start of Week 2 |
| Sample Contract Package | Sample video, 2D/3D landmark JSON, static and dynamic canonical poses, correct and incorrect assets, and expected QA results. | Whole team | Week 2 |
| Data and Benchmarks | Preprocessing scripts, data schema, signer-independent splits, golden set, depth-ambiguity set, licence notes, and quality report. | Member 1 | Weeks 1-10 |
| 2D/3D Pose Module | Landmark extraction, 3D reconstruction, reprojection, confidence, constraints, evaluation, and failure report. | Member 2 | Baseline Week 3; final Week 10 |
| Letter Recognition Module | 2D/3D baselines, temporal model where applicable, inference API, metrics, confusion analysis, and ablation evidence. | Member 3 | Baseline Week 3; final Week 10 |
| Canonical Pose Library | Static poses, dynamic trajectories, variants, source records, versions, review states, and the interactive pose viewer. | Member 4 | MVP Week 8; final Week 10 |
| Asset Generation Module | Deterministic PNG and video generation, camera and visual specification, generation parameters, batch command, and optional style experiment. | Member 5 | Internal MVP Week 5; prototype Week 8; final Week 10 |
| QA and Risk System | File, 2D, 3D, trajectory, and semantic checks; difference visualisation; risk result; blocking rules; and human review queue. | Member 6 | Internal MVP Week 5; prototype Week 8; final Week 10 |
| Internal End-to-End MVP | A minimally connected workflow used by the team to expose integration risks before the client milestone. | Member 6 with whole team | Week 5 |
| Client Prototype | Stable, rehearsed, and demonstrable workflow showing source video, pose, prediction, canonical pose, asset, QA comparison, review status, and known limitations. | Whole team | Week 8 |
| Client Milestone Record | Meeting agenda, prototype evidence, client-company feedback, decisions, accepted changes, deferred requests, risks, and revised priorities. | Manager and Customer Liaison | Week 8 |
| Final Integrated Demonstration | Updated traceable workflow incorporating the agreed Week 8 client feedback. | Member 6 with whole team | Week 10 |
| Approved Asset Package | Versioned PNG files, optional SVG files, short videos, thumbnails, metadata, licences, QA results, and review records. | Members 4-6 | Week 10 |
| Tests and Reproduction Package | Unit, contract, integration, end-to-end tests, dependency specification, configuration, weight-download instructions, and clean-environment evidence. | Whole team | Expanded weekly; final Week 10 |
| Final Report and Presentation | Architecture, methods, experiments, ethics, limitations, community involvement, failures, results, and individual contributions. | Whole team | Week 10 |

## 7. Definition of Done

A story or module is complete only when all applicable conditions below are satisfied.

### Functionality

- The module runs in a clean documented environment.
- Normal and failure paths return clear, actionable results.
- The agreed end-to-end MVP can be demonstrated.

### Testing

- Relevant unit, contract, integration, regression, and end-to-end tests pass.
- Golden-set results and high-risk subset results are recorded.
- A defect fix includes a reproducible test where practical.

### Experiments

- Baseline, improvement, metrics, configuration, failure cases, and limitations are recorded.
- Results identify the code commit, data version, pose or model version, and configuration.
- Average performance does not hide critical letter-specific or depth-ambiguity failures.

### Traceability

- The chain from source video to pose, recognition, canonical pose, generation, QA, and review remains versioned and inspectable.
- Approved outputs are separated from drafts, experiments, and caches.
- Model, weight, dataset, API, and output licences are documented.

### Language Accuracy and Responsible Release

- Automatic QA has completed successfully.
- A fluent or native signer has performed the initial review.
- A Deaf linguistic consultant has completed final language approval for released assets.
- The reviewer, date, version, decision, and changes are recorded.

### Accessibility

- Dynamic content has a static alternative and motion explanation.
- Basic keyboard and reduced-motion behaviour has been checked.
- Status, uncertainty, and errors are understandable without relying only on colour.

### Individual Contribution

- Every member has independent code, experiments, tests, documentation, pull requests or reviews, and a demonstrable result.
- Work described as "mostly complete," "working only on one computer," or "waiting for testing" is not Done.

## 8. Initial Risks and Responses

| Risk | Impact | Planned Response |
|---|---|---|
| Monocular 3D reconstruction is unstable. | Incorrect depth may affect recognition and generation. | Use a pretrained baseline, reprojection, temporal and kinematic checks, confidence, model comparison, and a manual review queue. |
| Project scope is too large. | Multiple languages may remain incomplete. | Complete one-language MVP first; reduce languages before letters; retain at least one static, one dynamic, and one depth-ambiguity case. |
| Team members wait for upstream modules. | Later modules have no early evidence. | Freeze interfaces, use simulated contract inputs, and work in three parallel pairs. |
| AI generation changes the hand shape. | An attractive asset may be linguistically wrong. | Prioritise deterministic 3D rendering; restrict AI to style; require automatic QA and human language review. |
| Expert review is unavailable late in the project. | Final assets cannot be approved. | Arrange review early, submit in batches, and preserve an explicit pending-review status. |
| Dataset leakage inflates recognition results. | Reported performance is misleading. | Split by signer and source video; freeze golden and ambiguity sets; audit manifests. |
| Interfaces change repeatedly. | Multiple modules require rework. | Draft v0.1 in Week 1 after client discovery, freeze by the start of Week 2, add compatible optional fields, and require whole-team approval for breaking changes. |
| Client expectations are discovered too late. | The Week 8 prototype may solve the wrong problem. | Hold the joint planning milestone in Week 1, record decisions and open questions, confirm the prototype scenario, and maintain regular client checkpoints. |
| Model or asset licences are unsuitable. | Outputs may not be publishable or commercially reusable. | Keep a model register; review code, weights, data, API, and output licences separately before adoption. |
| Individual contribution is unclear. | Team coordination and assessment become difficult. | Require weekly issues, pull requests, metrics, documentation, review evidence, and personal demonstrations. |

## 9. Plan Review and Change Process

This is an initial plan, not a fixed contract. At the end of every iteration, the team will:

1. compare committed stories with accepted stories;
2. review quantitative results, client feedback, failure cases, and new risks;
3. update estimates and priorities using measured velocity and evidence;
4. record significant changes to scope, interfaces, schedule, or model choices;
5. select one or two concrete process improvements for the next iteration; and
6. update the GitHub issues, documentation, and system status table so that the plan and implementation remain consistent.

The Week 8 client-company milestone is a formal planning and validation point. It is not only a presentation. The team will prepare a working prototype, a concise list of known limitations, evidence for the main design decisions, and specific questions requiring client input. After the meeting, the manager and customer liaison will publish the agreed decisions and convert approved changes into prioritised Week 9 stories.

The final measure of success is not the number of models tested. Success means delivering a reproducible, verifiable, extensible, and responsibly reviewed fingerspelling asset pipeline driven by 3D hand-pose evidence.


