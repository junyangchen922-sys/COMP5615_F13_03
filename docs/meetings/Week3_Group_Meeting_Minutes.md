# Week 3 Group Meeting Minutes

## PG1 - Depth-Disambiguated Fingerspelling Synthesis: A Pose-Verified Pipeline for Multilingual Sign Language Assets

|  |  |
| --- | --- |
| **Group Formal Tag:** | COMP5619_F13_03 |
| **Tutor Name:** | Yichao Hao |
| **Client Name:** | See Me Please |

### Group members details

(indicate if any member is doing multiple units)

| **No.** | **Student Name** | **Student ID** | **Student Unikey** | **XP-Roles** |
| --- | --- | --- | --- | --- |
| **1** | Kejia Cao | 560023062 | kcao0888 | Manager |
| **2** | Kaiyi Cao | 550576310 | kcao0484 | Tracker |
| **3** | Yushu Lu | 560281259 | luyulu0417 | Customer liaison |
| **4** | Donghai | 550311401 | dyin0588 | Programmer |
| **5** | Junyang Chen | 550633565 | jche0043 | Tester |
| **6** | Yueyi Song | 550485610 | yson0655 | Doomsayer |
| **7** |  |  |  |  |
| **8** |  |  |  |  |
|  |  |  |  |  |

**Attendances:** Kejia Cao, Kaiyi Cao, Yushu Lu, Donghai, Junyang Chen, Yueyi Song

**Apologies:** None

**Submission Date:** 21/08/2026

---

## Weekly Group Meeting Minutes

Time: 11 August 2026, 19:00–19:28, 1st Group Meeting

Venue: Zoom (Online Meeting)

Meeting Minute Taker: Yushu Lu

| # | Agenda Item | Description/ Comments | Decision/Action | Who? | Items for escalation |
| --- | --- | --- | --- | --- | --- |
| 1 | What has been completed? | The team further reviewed the client email, Project Summary, and Background Documents and developed a clearer shared understanding of the PG1 project requirements. The team also discussed the preliminary technical direction, administrative requirements, GitHub arrangements, and preparation for the first client meeting. | Use the updated project understanding to prepare for the first client meeting and further refine the proposed technical approach. | All team members | The detailed project scope, expected level of automation, dataset access, and technical deliverables still require confirmation from the client. |
| 2 | What is in progress? | The team is completing the Data Sharing Agreements, preparing USYD student email information for client GitHub access, refining the proposed semi-automatic pipeline, and preparing questions for the first client meeting. The team is also coordinating availability for a regular weekly client meeting. | Complete all administrative requirements and prepare a structured list of technical and project-related questions for the client. | All team members; KEJA for client communication | Dataset access, client GitHub access, meeting schedule, and confirmation of the technical scope depend on the client. |
| 3 | What is working well? | The team has established a shared preliminary technical direction based on a semi-automatic pipeline. The proposed workflow separates gesture or video input, hand landmark extraction, 3D skeleton or pose representation, asset rendering, and human verification, allowing different technical areas to be investigated in parallel. | Continue refining the semi-automatic pipeline as the current working technical direction while waiting for client confirmation. | All team members; KEJA for client communication | None at this stage. The proposed pipeline will be validated with the client. |
| 4 | What needs improvement? | Several important requirements remain uncertain, including the exact scope of Stream A and Stream B, the expected automation level, dataset access restrictions, privacy boundaries, supported tools and licensing, and the expected validation process. | Consolidate these uncertainties into the client meeting agenda and prepare recommendations or hypotheses for discussion rather than only open-ended questions. | All team members | Client clarification is required for project scope, dataset/privacy restrictions, licensing, validation requirements, and technical expectations. |
| 5 | Reminders | All members must sign and upload the Data Sharing Agreement, submit their unavailable times for weekly meeting scheduling, review the client materials, and prepare for the first client meeting. The client meeting agenda should be sent at least one day before each meeting. | Complete all required administrative and meeting preparation tasks before the client meeting. | All team members | None |
| 6 | What needs to be completed before the next meeting? | The team needs to complete the Data Sharing Agreement process, consolidate student email addresses, confirm the client meeting time, finalise the first client meeting agenda, and prepare issues, questions, risks, and initial recommendations for discussion with Joss. | Complete all administrative preparation and prepare a structured agenda and question list before the first client meeting. | All team members; KEJA for client communication; Yushu Lu for agreement and email consolidation | Confirmation from Joss is required for the regular meeting schedule, dataset access, GitHub access, and unresolved project requirements. |
| 7 | What’s Next | Conduct the first formal client meeting to confirm the project scope, technical direction, deliverables, dataset access, privacy requirements, GitHub workflow, and ongoing communication arrangements. | Use the outcomes of the client meeting to refine the technical pipeline, assign more specific technical responsibilities, and establish the next development tasks. | All team members | The final technical direction and immediate implementation priorities depend on the outcomes of the first client meeting. |
| … | ….. |  |  |  |  |

### Main Discussions

- The team reviewed the client email, Project Summary, and Background Documents to ensure that all members had a consistent understanding of the PG1 project scope and expectations.

- The team further discussed the preliminary technical direction and considered a semi-automatic pipeline in which gesture input is converted into hand landmarks or joint coordinates, mapped onto a 3D skeleton or hand pose, rendered into visual assets, and then checked through human verification or manual correction.

- The team discussed the expected output formats, including SVG/vector assets, PNG images, and MP4/video files, together with the need for consistent naming conventions for generated assets.

- Administrative requirements were discussed, including signing the Data Sharing Agreement, uploading signed copies to Google Drive, and preparing all members’ USYD email addresses for client GitHub access.

- The team confirmed that both the Client GitHub repository and the USYD Enterprise GitHub repository need to be maintained, with important code, documentation, and project artifacts mirrored across both repositories as closely as practical.

- The team discussed the expected working process for weekly client meetings, including sending the agenda at least one day in advance, preparing a short showcase of recent work, identifying issues and risks before the meeting, and preparing recommendations or hypotheses rather than only asking open-ended questions.

- Privacy and resource-use requirements were also discussed. Client data should remain within the approved AWS environment unless explicit permission is granted, and external AI services, cloud resources, paid APIs, or software should not be used with client-sensitive data without prior approval.

### Key Takeaways

- The semi-automatic pipeline remains the team’s preliminary technical direction, with AI and computer vision supporting landmark extraction and pose processing while human verification remains part of the final workflow.

- The current technical approach is still provisional and should be confirmed with Joss during the first formal client meeting, particularly regarding project scope and the expected level of automation.

- The team needs to maintain both the Client GitHub repository and the USYD Enterprise GitHub repository throughout the project.

- Data privacy is a major project constraint, and client-sensitive data must not be moved outside the approved environment or uploaded to external AI or cloud services without explicit approval.

- Weekly client meetings will be the main channel for discussing project questions, risks, technical issues, and next steps.

- Immediate priorities are to complete the Data Sharing Agreement process, provide student email information for GitHub access, confirm the client meeting schedule, and prepare a structured agenda and question list.

### What Happened

- The team continued the preliminary technical investigation started after the previous group meeting and developed a clearer semi-automatic pipeline concept for the project.

- Team members reviewed the client email, Project Summary, and Background Documents to improve the team’s shared understanding of the project.

- Administrative requirements for Data Sharing Agreements, GitHub access, data privacy, and repository management were identified and discussed.

- The team established a clearer process for preparing weekly client meetings, including agendas, showcases, questions, risks, recommendations, and proposed next steps.

- The proposed technical approach remains subject to confirmation during the first client meeting.

### What’s Next

- All team members are responsible for signing the Data Sharing Agreement and uploading the signed copy to Google Drive.  
Deliverable: Signed Data Sharing Agreement uploaded to the shared folder.

- Yushu Lu is responsible for consolidating the signed agreement files after all signatures are collected.  
Deliverable: Completed agreement package ready for client submission.

- Yushu Lu is responsible for compiling all team members’ USYD student email addresses for client GitHub access.  
Deliverable: Complete student email list ready to be sent to the client.

- Joe is responsible for collecting all members’ unavailable times for the regular weekly client meeting.  
Deliverable: Consolidated availability information for scheduling.

- All team members are responsible for preparing the first client meeting agenda, including project questions, risks, issues, and initial recommendations or hypotheses.  
Deliverable: Structured client meeting agenda and discussion list completed before the first client meeting.

- All team members are responsible for further refining the proposed semi-automatic pipeline before the first client meeting.  
Deliverable: Updated preliminary technical approach ready for discussion with Joss.

---

## Weekly Group Meeting Minutes 2

**Time:** 21 August 2026, 13:05–13:42, 2nd Group Meeting  
**Venue:** Online Video Meeting  
**Meeting Minute Taker:** Yushu Lu

| # | Agenda Item | Description/ Comments | Decision/Action | Who? | Items for escalation |
| --- | --- | --- | --- | --- | --- |
| 1 | What has been completed? | The team reviewed the outcomes of the first client meeting and developed a clearer understanding of the project scope and expected deliverables. The client confirmed that the project should initially focus on Auslan while keeping the pipeline extensible to the other target sign languages.<br><br>The team also clarified that the final delivery should include generated visual assets such as SVG, PNG, and video outputs, together with a reusable pipeline that can generate new assets from future gesture inputs.<br><br>Preliminary technical investigation of MediaPipe Hands and 3D hand modelling approaches has also been conducted. | Use the client-confirmed requirements as the basis for further technical development and divide the pipeline into several technical work areas. | All team members | Dataset access and any additional computing or GPU resources may still require client support. |
| 2 | What is in progress? | The team is currently refining the technical pipeline. MediaPipe Hands is being investigated for extracting 21 hand landmarks and producing standardised hand-coordinate data.<br><br>The team is also investigating additional 3D modelling approaches to compensate for limitations in MediaPipe depth estimation, particularly for occlusion and inaccurate Z-axis information.<br><br>Research on converting standardised 3D hand models into SVG, PNG, and video assets is also beginning. | Continue technical investigation of MediaPipe, 3D hand reconstruction, pose standardisation, occlusion handling, and asset generation. | Technical tasks will be divided among the team according to the three main pipeline stages. | Additional GPU or cloud computing resources may need to be requested from the client if local computing resources are insufficient. |
| 3 | What is working well? | The project now has a clearer modular technical structure. The team identified three major stages:<br><br>1. Input to 3D model<br><br>2. Model standardisation and pose representation<br><br>3. Model to final visual assets<br><br>This structure provides a clearer basis for dividing the project into parallel technical tasks.<br><br>MediaPipe also provides an existing pre-trained solution for extracting 21 hand landmarks, reducing the amount of work required for the initial hand landmark extraction stage. | Continue using the three-stage pipeline structure as the current basis for technical development and task allocation. | All team members | None at this stage. |
| 4 | What needs improvement? | MediaPipe can estimate hand landmarks and XYZ coordinates, but its depth estimation may not provide sufficiently accurate true 3D information, particularly when the hand is rotated or when one hand occludes another.<br><br>The team therefore needs to investigate how MediaPipe output can be combined with additional 3D modelling or reconstruction methods to improve pose accuracy.<br><br>The visual design of the final static assets also requires further research, particularly how movement and dynamic fingerspelling can be represented clearly and aesthetically in static vector images. | Investigate additional 3D reconstruction methods and develop several possible visual asset styles for comparison. | Technical team members according to assigned work areas | The preferred visual asset style and representation may need to be confirmed with the client after several candidate designs are prepared. |
| 5 | Reminders | The group needs to complete several course and project administration tasks this week.<br><br>All members need to complete their weekly individual progress report. The group also needs to complete the required AI Use acknowledgement documentation.<br><br>The assigned technical document sections should be completed before Saturday night so that they can be reviewed and consolidated.<br><br>The team also needs to prepare a group presentation, with all members contributing to the presentation slides. | Complete the required documentation, individual progress reports, assigned technical sections, and presentation materials according to the agreed deadlines. | All team members | None. |
| 6 | What needs to be completed before the next meeting? | The team needs to complete the current technical documentation and further investigate the technologies required for each stage of the pipeline.<br><br>Members responsible for the asset-generation stage should investigate possible approaches for generating SVG, PNG, and video outputs from 3D pose information.<br><br>Several candidate styles for vector assets should also be investigated so that the team can later present different options to the client.<br><br>A unified intermediate data format also needs to be further developed. The representation should support both hands and preserve their relative positions to the arms and torso where necessary. | Complete assigned technical research, prepare technical documentation, and develop an initial unified representation and asset-generation approach before the next project discussion. | All team members according to assigned technical areas | Client feedback may be required to select the final visual asset style and determine whether additional computing resources are required. |
| 7 | What’s Next | The next stage is to move from high-level pipeline planning toward early technical experimentation.<br><br>The team will test hand landmark extraction, investigate more reliable 3D pose reconstruction, define a consistent intermediate pose format, and research methods for generating visual assets from the standardised pose representation.<br><br>The project will initially use Auslan as the main development case, while the overall design should remain reusable for the other target sign languages. | Begin early technical prototyping for each stage of the pipeline and prepare initial technical results and asset-generation options for future client discussion. | All team members according to task allocation | Dataset access, preferred visual asset design, and additional computing requirements may need further discussion with the client. |
| … | ….. |  |  |  |  |

### Main Discussions

- The team reviewed the outcomes of the first client meeting and confirmed that the initial technical development should focus on Auslan while keeping the pipeline extensible to the other target sign languages.

- The team confirmed that the expected final outputs include SVG, PNG, and video assets, together with a reusable pipeline that can process future gesture inputs and generate new assets.

- The client does not currently require a fixed accuracy percentage. The accuracy requirement will be evaluated after the first working outputs are available, and the system should ideally support learning from human corrections and feedback.

- The team discussed the possibility of packaging the final pipeline with a simple user interface so that non-technical client users can operate the system without directly interacting with complex technical tools.

- MediaPipe Hands was discussed as the main initial technology for extracting 21 hand landmarks from gesture input and converting these landmarks into a standardised coordinate representation.

- The team identified limitations in MediaPipe depth estimation. Although MediaPipe provides XYZ coordinates, the resulting representation may not provide sufficiently reliable true 3D information in all situations.

- Additional 3D modelling or reconstruction approaches are being investigated to validate or improve the MediaPipe hand pose, particularly when hand rotation, depth ambiguity, or occlusion occurs.

- Stream B was discussed as primarily relating to hand occlusion, especially cases where one hand partially blocks another hand.

- The technical workflow was divided into three major stages: input to model, model standardisation, and model to final visual assets.

- The team discussed researching how the final vector assets should visually represent hand shapes and movement. Multiple possible visual styles may be prepared and presented to the client as alternative options.

- The team discussed using a unified intermediate representation containing information for both hands and, where necessary, their relative positions to the arms and torso.

- Blender and other asset-generation technologies were identified as areas that team members could further investigate.

- The team also discussed this week's administrative requirements, including the AI Use acknowledgement, individual progress reports, technical documentation, and the upcoming group presentation.

### Key Takeaways

- The project scope is now clearer following the first client meeting.

- Auslan will be used as the main initial development and testing language.

- Final deliverables should include SVG, PNG, video assets, and a reusable generation pipeline.

- A fully automatic solution is not required. Human validation and correction can remain part of the pipeline.

- MediaPipe Hands provides a useful starting point for extracting 21 hand landmarks but may not provide sufficiently reliable depth information by itself.

- Additional 3D reconstruction or validation methods should therefore be investigated.

- The technical pipeline can be divided into three main stages: input to model, model standardisation, and model to asset generation.

- Stream B primarily concerns hand occlusion and depth ambiguity.

- A unified intermediate data representation should support both hands and their relative spatial relationships.

- Multiple visual asset designs should be investigated before the final representation is selected with client feedback.

- The team should now move from general project planning toward early technical prototyping.

### What Happened

- The first client meeting was completed after the previous group meeting.

- Several uncertainties identified during the previous group meeting were clarified, including the initial language focus, expected outputs, automation level, and general pipeline direction.

- The team confirmed that development should begin with Auslan rather than attempting all target sign languages simultaneously.

- The expected deliverables were clarified as visual assets including SVG, PNG, and video, together with a reusable pipeline.

- The team conducted initial investigation into MediaPipe Hands and its 21-landmark hand representation.

- The preliminary pipeline proposed during the previous meeting was further refined into three major technical work stages.

- Technical limitations involving 3D depth estimation and hand occlusion were identified as important areas requiring further investigation.

- Administrative tasks and presentation requirements for the current week were reviewed and assigned.

### What’s Next

- **Kejia and the input/3D modelling team** are responsible for continuing investigation of MediaPipe-based landmark extraction and additional 3D reconstruction methods.  
**Deliverable:** Preliminary technical approach for converting gesture input into a reliable 3D hand representation.

- **The model standardisation team** is responsible for investigating the unified intermediate representation for hand poses, including support for both hands and relevant body-relative positioning.  
**Deliverable:** Initial specification of the standardised pose data format.

- **The asset-generation team** is responsible for researching approaches for converting 3D pose information into SVG, PNG, and video assets.  
**Deliverable:** Preliminary asset-generation workflow and technology options.

- **The asset-generation team** is also responsible for researching different vector-asset styles and methods for representing movement in static images.  
**Deliverable:** Several candidate visual representation options with advantages and disadvantages for future client discussion.

- **All team members** are responsible for completing their assigned technical document sections before the agreed deadline.  
**Deliverable:** Completed technical content ready for team review and consolidation.

- **All team members** are responsible for completing their individual weekly progress reports and the required AI Use acknowledgement.  
**Deliverable:** Completed weekly administrative documents.

- **All team members** are responsible for contributing their assigned section to the group presentation.  
**Deliverable:** Completed presentation slides integrated into the shared presentation.

- **The team** is responsible for beginning early technical prototyping using the agreed pipeline structure.  
**Deliverable:** Initial experimental results that can be reviewed internally and discussed with the client in a future meeting.

---

## Weekly Client Meeting Minutes

**Time:** 20 August 2026, 10:00 AM  
**Venue:** Online Meeting  
**Meeting Minute Taker:** Yushu Lu, prepared from the meeting transcript  
**Attendances:** Kejia (Kyla), Joss  
**Apologies:** Not recorded

| # | Agenda Item | Description/ Comments | Decision/Action | Who? | Items for escalation |
| --- | --- | --- | --- | --- | --- |
| 1 | What has been completed? | The team reviewed the project documentation before the meeting and prepared a set of questions regarding the project scope, deliverables, dataset access, technical direction, licensing, privacy, and expected level of automation. Initial discussions within the team had also produced a preliminary semi-automatic pipeline concept. | Use the client feedback from this kickoff meeting to update the team's understanding of the project scope and refine the preliminary technical approach. | Student team | Further clarification is still required regarding Stream B and some dataset privacy boundaries. |
| 2 | What is in progress? | Dataset access, service access, GitHub repository setup, and detailed technical planning are currently in progress. The team is also refining the proposed pipeline based on the client's feedback. | Joss will follow up on dataset access, service permissions, GitHub setup, and unresolved project questions. The team will begin reviewing the dataset once access is provided. | Joss and student team | Dataset access, service permissions, privacy restrictions, and Stream B scope require further confirmation from the client side. |
| 3 | What is working well? | The team and client reached a shared understanding of the main technical direction. The proposed solution should use a reusable and generic gesture representation rather than creating a separate technical solution for every sign language. A skeleton-based representation using nodes and edges was discussed as a suitable direction.<br><br>The client also agreed that a semi-automated workflow with human validation is acceptable. | Continue investigating a generic skeleton-based gesture representation and semi-automatic pipeline, initially focusing on Auslan. | Student team | None at this stage. |
| 4 | What needs improvement? | Some aspects of the project remain unclear. In particular, the exact scope of Stream B requires further clarification. Dataset privacy restrictions and permissions for external tools and services also need to be confirmed.<br><br>No fixed accuracy target can currently be defined because the client needs to observe the initial pipeline output before determining appropriate expectations. | Joss will clarify Stream B, privacy boundaries, and service permissions. Accuracy will be evaluated iteratively after an initial working pipeline is available. | Joss | Stream B scope, dataset privacy boundaries, tool and service permissions. |
| 5 | Reminders | The team should focus on Auslan first rather than attempting to support all target sign languages simultaneously. However, the underlying representation and pipeline should be designed so that it can later be extended to other languages.<br><br>The team should also prepare questions and discussion points before each weekly client meeting and send the agenda at least one day in advance. | Prioritise Auslan for the initial implementation while keeping the architecture generic and extensible.<br><br>Prepare future client meeting agendas and questions in advance | Student team, with Kejia responsible for client communication | None. |
| 6 | What needs to be completed before the next meeting? | The client needs to provide or confirm dataset access, clarify privacy restrictions, confirm available services and licensing arrangements, establish the GitHub repository connection, and provide further clarification regarding Stream B.<br><br>The student team needs to review the dataset once access is granted and use the clarified requirements to further refine the technical approach. | Complete the outstanding access and clarification tasks and begin technical investigation based on the actual dataset. | Joss for client-side access and clarification tasks; student team for dataset review and technical investigation | Any unresolved access, privacy, licensing, or Stream B issues should be raised again at the next client meeting. |
| 7 | What’s Next | The immediate priority is obtaining access to the dataset and using it to better understand the available gesture information. The team will then refine the pipeline architecture and begin developing an initial Auslan-focused implementation.<br><br>The project should ultimately support structured gesture representation, static asset generation, and video generation while retaining human verification where necessary. | Obtain dataset access, analyse the data, refine the technical pipeline, and prepare an initial implementation plan for Auslan. | Joss and student team | Technical priorities may need to be adjusted after the team reviews the actual dataset. |
| … | ….. |  |  |  |  |

### Main Discussions

- The team and Joss discussed the overall project scope and confirmed that the primary goal is to develop a reusable pipeline for generating fingerspelling assets rather than creating separate solutions for individual sign languages.

- Joss suggested using a structured skeleton representation based on nodes and edges to describe hand shapes. The pipeline should interpret this representation and use it to generate visual assets.

- The team discussed the language scope. Joss recommended focusing on Auslan first while designing the underlying abstraction so that it can later support other sign languages.

- The expected outputs were discussed and include static assets such as SVG and PNG files, as well as video outputs.

- SVG was discussed as an appropriate primary static output format because it can be used across different platforms.

- Video generation may be achieved by tweening or interpolating between different letter poses rather than manually producing every animation.

- Stream A was discussed as the main technical pipeline. Stream B was associated with research into occlusion, particularly situations where one hand overlaps or blocks another hand. Joss agreed to further clarify the exact scope of Stream B.

- The team discussed the expected automation level. A fully automated pipeline is not required. Because monocular video can produce inaccurate depth and coordinate estimates, human validation and correction may be necessary before final assets are produced.

- Joss agreed that human corrections could potentially be fed back into the system to improve future model outputs.

- The team asked about expected accuracy. Joss explained that it is difficult to define a fixed percentage before seeing an initial implementation. Accuracy should instead be improved iteratively after the pipeline begins producing results.

- The involvement of Auslan and sign language experts was discussed. Expert validation should occur once the team has produced reasonably confident outputs, rather than immediately or only at the end of the project.

- Dataset access was identified as the highest immediate priority. Joss agreed to contact Katie regarding AWS access and, if necessary, investigate an alternative way to provide access.

- Privacy restrictions around the dataset were discussed. The exact boundaries of where and how the data can be processed still require confirmation.

- The team asked about licensing and access to tools such as MediaPipe and other services. Joss agreed to confirm the relevant permissions.

- GitHub workflow was discussed. Joss proposed connecting or mirroring the university repository with the client's repository so that project work can be maintained in both environments.

- A regular weekly client meeting was agreed for Thursday at 10:00 AM. The team should send questions and an agenda before future meetings.

### Key Takeaways

- The project should develop a generic and reusable fingerspelling asset generation pipeline rather than separate solutions for each sign language.

- Auslan should be the initial implementation focus.

- The gesture representation should be designed so that it can later support additional sign languages.

- A skeleton-based representation using nodes and edges is the current preferred conceptual direction.

- Expected outputs include SVG, PNG, and video assets.

- Video may be generated through interpolation between letter poses.

- The pipeline does not need to be fully automated.

- Human validation and manual correction are acceptable and are expected to form part of the output validation process.

- Accuracy will be evaluated iteratively rather than against a predefined percentage at the beginning of the project.

- Expert validation should occur after the team has produced sufficiently stable outputs.

- Dataset access is the immediate project priority.

- Stream B, privacy boundaries, and some service permissions still require clarification.

- Weekly client meetings will be held on Thursdays at 10:00 AM.

### What Happened

- The first formal client kickoff meeting was conducted with Joss.

- The team presented its main questions regarding scope, deliverables, dataset access, automation, licensing, privacy, and technical expectations.

- The client clarified that the project should focus first on Auslan while maintaining a generic architecture for future languages.

- The expected output formats and high-level pipeline direction were discussed.

- The team and client agreed that a semi-automated pipeline with human validation is acceptable.

- Dataset access was confirmed as the highest immediate priority.

- Several outstanding client-side actions were identified, including dataset access, service permissions, GitHub setup, privacy clarification, and Stream B clarification.

- A regular weekly client meeting time of Thursday at 10:00 AM was agreed.

### What’s Next

- Joss is responsible for following up with Katie regarding access to the client dataset.  
**Deliverable:** Dataset access provided to the student team.

- Joss is responsible for confirming the privacy boundaries associated with the dataset.  
**Deliverable:** Clear instructions describing where and how the dataset may be processed.

- Joss is responsible for confirming which services, tools, and licenses are available to the team.  
**Deliverable:** Confirmed list of permitted services and relevant licensing arrangements.

- Joss is responsible for clarifying the scope and expectations of Stream B.  
**Deliverable:** Clear definition of Stream B for the student team.

- Joss is responsible for progressing the GitHub repository connection or mirroring arrangement.  
**Deliverable:** Repository workflow established between the university and client environments.

- Kejia is responsible for preparing and sending the agenda before the next client meeting.  
**Deliverable:** Meeting agenda sent to Joss at least one day before the next meeting.

- The student team is responsible for reviewing and analysing the dataset once access is granted.  
**Deliverable:** Initial dataset findings and follow-up technical questions.

- The student team is responsible for refining the preliminary pipeline based on the client clarification received during the kickoff meeting.  
**Deliverable:** Updated Auslan-focused pipeline proposal for further technical development.

---

## Individual Progress Reports

### Yushu Lu

**Name:** Yushu Lu  

**Student ID:** 560281259

#### Goals

Further develop my understanding of the PG1 project, participate in preparation for the first client meeting, clarify the proposed semi-automatic technical pipeline, and support the team with project administration and coordination tasks such as Data Sharing Agreement consolidation and student email preparation.

#### Progress Made

I reviewed the client email, Project Summary, Background Documents, and the team’s internal discussion materials to improve my understanding of the PG1 project requirements.

I participated in the weekly group meeting and further developed my understanding of the proposed semi-automatic pipeline. The current concept includes gesture or video input, hand landmark or joint coordinate extraction, mapping to a 3D skeleton or hand pose, visual asset generation, and human verification or correction.

I also contributed to the team’s administrative preparation by helping consolidate the signed Data Sharing Agreements and compiling the team members’ USYD student email addresses for client GitHub access.

After the first client meeting, I gained a clearer understanding that the project should initially focus on Auslan while using a generic gesture representation that can later be extended to other sign languages. I also understood that the pipeline does not need to be fully automated and that human validation can form part of the final workflow.

Overall, the goals for this week were largely achieved, although further technical investigation is still required once access to the client dataset is provided.

#### Blockers to Progress/Issues

The main blocker is that access to the client dataset has not yet been fully confirmed. Without reviewing the actual dataset, it is difficult to make detailed implementation decisions or evaluate the most suitable technical methods.

Some project requirements also still require further clarification, including the exact scope of Stream B, dataset privacy boundaries, available services and licensing permissions, and the detailed validation process.

These issues currently limit deeper technical implementation and will need to be resolved through further client communication and dataset access.

### Junyang Chen

**Name:** Junyang Chen  

**Student ID:** 550633565

#### Goals

1. Attend the first client meeting and clarify the project scope, deliverables, and workflow.

2. Contribute to completing the group project proposal.

3. Complete Section 3, *Proposed Technical Architecture & Computational Solutions*, of the proposal.

#### Progress Made

1. Attended the first meeting with the client. The team confirmed that the project will focus initially on Auslan while designing a reusable pipeline that can later support other sign languages.

2. Clarified key requirements, including SVG, PNG, and video outputs; a semi-automated workflow with engineer validation of 3D hand coordinates; and ongoing feedback to improve accuracy.

3. Confirmed that Stream A is the main technical pipeline, while Stream B focuses on research challenges such as hand occlusion.

4. Completed Section 3 of the project proposal, covering the proposed technical architecture, data processing workflow, 2D-to-3D reconstruction, canonical pose representation, asset generation, QA, testing, and deployment considerations.

5. Collaborated with the team to prepare the full proposal for completion this week.

#### Blockers to Progress/Issues

No major blockers currently. The team is awaiting AWS dataset access and final confirmation of privacy boundaries, available services, and relevant tool licensing.

### Donghai Yin

**Name:** Donghai Yin  

**Student ID:** 550311401

#### Goals

1. Develop a clearer understanding of the project scope and technical requirements after client clarification.

2. Further understand the XP development process and my responsibilities within the team.

3. Contribute to project planning and prepare for the transition from initial research to technical implementation.

#### Progress Made

1. Reviewed the outcomes of the first client meeting and the updated project requirements. I developed a clearer understanding that the initial implementation should focus on Auslan while using a reusable skeleton-based representation that can later be extended to other sign languages.

2. Reviewed the expected pipeline outputs, including SVG, PNG and video assets, and gained a better understanding of how the structured 3D hand-pose representation connects to the final asset-generation process.

3. Signed and reviewed the Data Sharing Agreement and became familiar with the privacy, confidentiality and data-handling requirements for client-provided data.

4. Contributed to the Project Scope and Proposal Report, particularly the project management sections, and participated in discussions on project planning, responsibilities, risks and development approach.

5. The main goals from the previous week have largely been satisfied, and I am now preparing to move towards my assigned technical implementation work.

#### Blockers / Issues

1. Access to the client dataset and some implementation details still need to be finalised before full technical development can begin.

2. Some technical interfaces, evaluation criteria and acceptance thresholds still require further confirmation and refinement by the team and client.

3. My main technical implementation work has not yet started, as this week has primarily focused on scope clarification, project planning and proposal preparation.

### Kaiyi Cao

**Name:** Kaiyi Cao  

**Student ID:** 550576310

#### Goals

1. Complete the v1.2 iteration of the project development manual.

2. Standardise the cross-platform Python development environment for Windows and macOS.

3. Document the recommended Jupyter and MediaPipe development workflows.

4. Improve the organisation and maintainability of the project documentation.

#### Progress Made

1. Completed the v1.2 iteration of the development manual, providing clearer setup instructions, development conventions, dependency-management rules, and troubleshooting guidance.

2. Standardised the development environment around Python 3.11.15 and uv, including the shared project configuration and dependency lock file.

3. Added cross-platform setup instructions for Windows and macOS, together with a fallback workflow using standard venv and pip.

4. Added an optional Jupyter development workflow for data exploration, landmark visualisation, model-error analysis, and reproducible experiments.

5. Documented the MediaPipe Hand Landmarker baseline, including the selected Tasks API, execution modes, version policy, platform compatibility, and installation procedure.

6. Reorganised the project documentation and updated the README navigation to make planning documents, meeting minutes, and development guidelines easier to locate.

7. Recorded the completed work through five new commits on the Kaiyi branch.

#### Blockers / Issues

No major blockers currently. The remaining work is to obtain team feedback, merge the updated documentation into the main branch, and verify the documented environment on different team members’ Windows and macOS devices. MediaPipe support on Intel-based macOS devices may also require an agreed fallback approach.

### Yueyi Song

**Name:** Yueyi Song  

**Student ID:** 550485610

#### Goals

1. Attend the client meeting and understand the updated project scope, goals, and client expectations.

2. Contribute to the proposal report by completing the Abstract, Introduction and Context of the Project, and Project Questions and Aims sections.

3. Help ensure that the proposal clearly explains the project background, purpose, research questions, and intended outcomes.

#### Progress Made

1. Attended the client meeting and gained a clearer understanding of the project background, client requirements, and expected deliverables.

2. Helped confirm the overall project scope and goals.

3. Worked on the proposal report, mainly contributing to the Abstract, Introduction and Context of the Project, and Project Questions and Aims sections.

4. Summarized the project purpose, context, key challenges, and aims based on the client discussion and team planning.

5. Collaborated with team members to refine the proposal content and make sure the written sections aligned with the confirmed project direction.

#### Blockers to Progress / Issues

No major blockers currently

### Kejia Cao

**Name:** Kejia Cao  

**Student ID:** 560023062

#### Goals

1. Participate in the client meeting and clarify the project requirements, objectives, and initial project scope.

2. Investigate the feasibility of using MediaPipe for hand landmark extraction as a baseline computer vision approach.

3. Set up the MediaPipe development environment and validate the end-to-end hand landmark detection workflow.

4. Develop an initial MediaPipe demonstration pipeline to support future project development and technical discussions.

#### Progress Made

1. Participated in the client meeting and discussed the project direction, requirements, and expected outcomes. The project scope was clarified to provide a clearer understanding of the problem domain and future development priorities.

2. Established a local computer vision development environment using Python 3.11, uv, and MediaPipe on a Windows-based machine.

3. Configured the MediaPipe Hand Landmarker environment and verified successful installation and execution of the MediaPipe Tasks API.

4. Conducted initial experiments using an Auslan image dataset to evaluate MediaPipe hand landmark detection performance.

5. Implemented a MediaPipe demo pipeline capable of processing input images and extracting 21 hand landmarks from detected hands.

6. Verified the generated landmark coordinates and confirmed that MediaPipe can provide hand joint information as the foundation for future skeleton-based processing.

7. Recorded the technical exploration and established a baseline implementation for future integration with the project pipeline.

#### Blockers / Issues

No major blockers currently. The current MediaPipe prototype successfully detects hand landmarks on suitable images; however, detection performance can vary depending on image quality, preprocessing methods, and hand visibility. Further investigation is required to determine the most appropriate approach for converting MediaPipe landmarks into a project-specific skeleton representation and integrating it into the complete project workflow.
