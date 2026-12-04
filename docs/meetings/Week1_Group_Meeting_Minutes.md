# Week 1 Group Meeting Minutes

PG1 - Depth-Disambiguated Fingerspelling Synthesis: A Pose-Verified
Pipeline for Multilingual Sign Language Assets

  Group Formal Tag:   COMP5619_F13_03
  ------------------- -----------------
  Tutor Name:         Yichao Hao
  Client Name:        See Me Please

Group members details

(indicate if any member is doing multiple units)

  No.   Student Name   Student ID   Student Unikey   XP-Roles
  ----- -------------- ------------ ---------------- ------------------
  1     Kejia Cao      560023062    kcao0888         Manager
  2     Kaiyi Cao      550576310    kcao0484         Tracker
  3     Yushu Lu       560281259    luyulu0417       Customer liaison
  4     Donghai        550311401    dyin0588         Programmer
  5     Junyang Chen   550633565    jche0043         Tester
  6     Yueyi Song     550485610    yson0655         Doomsayer
  7                                                  
  8                                                  
                                                     

Attendances: Kejia Cao, Kaiyi Cao, Yushu Lu, Donghai, Junyang Chen,
Yueyi Song

Apologies: None

Submission Date:            14/08/2026

-   Weekly Group Meeting Minutes Time: 11 August 2026, 19:00--19:28, 1st
    Group Meeting

Venue: Zoom (Online Meeting)

Meeting Minute Taker: Yushu Lu

  ----------------------------------------------------------------------------------------------------
  \#          Agenda Item    Description/ Comments Decision/Action   Who?            Items for
                                                                                     escalation
  ----------- -------------- --------------------- ----------------- --------------- -----------------
  1           What has been  The team reviewed the Use the current   All team        Final project
              completed?     PG1 project           project           members         scope and
                             description and       understanding as                  deliverables need
                             developed a shared    the basis for                     to be confirmed
                             understanding of the  further technical                 with the client.
                             project objectives.   investigation and                 
                             Preliminary research  client                            
                             on hand pose          discussion.                       
                             estimation,                                             
                             fingerspelling                                          
                             synthesis, and                                          
                             possible technical                                      
                             approaches was also                                     
                             discussed.                                              

  2           What is in     The team is           Continue          All team        Confirmation of
              progress?      investigating         technical         members; KEJA   the first client
                             suitable technologies investigation and for client      meeting and
                             for hand keypoint     prepare           communication   access to the
                             extraction, 3D hand   clarification                     client-provided
                             pose estimation,      questions for the                 dataset.
                             standardisation, and  first client                      
                             asset generation. The meeting.                          
                             first client meeting                                    
                             is also being                                           
                             arranged.                                               

  3           What is        The proposed use of a Continue          All team        None
              working well?  standardised 3D hand  investigating the members         
                             pose provides a clear 3D-pose-based                     
                             intermediate          pipeline as the                   
                             representation        preliminary                       
                             between video         technical                         
                             processing and final  direction.                        
                             asset generation. The                                   
                             modular pipeline also                                   
                             supports parallel                                       
                             development.                                            

  4           What needs     Several project       Prepare a         All team        Project scope,
              improvement?   requirements are      structured list   members         dataset, accuracy
                             still unclear,        of questions and                  criteria,
                             including the final   clarify these                     verification,
                             deliverables, dataset requirements                      licensing, costs,
                             details, supported    during the first                  and acceptance
                             sign languages,       client meeting.                   criteria need
                             accuracy                                                client
                             requirements,                                           clarification.
                             verification process,                                   
                             and acceptance                                          
                             criteria.                                               

  5           Reminders      All members should    Complete the      All team        None
                             prepare a short       required          members         
                             self-introduction and preparation                       
                             review the project    before the first                  
                             description, shared   client meeting.                   
                             technical materials,                                    
                             and relevant tools                                      
                             before the client                                       
                             meeting.                                                

  6           What needs to  The team needs to     Each member will  All team        Client
              be completed   complete preliminary  investigate a     members         confirmation is
              before the     technical research,   relevant                          required for the
              next meeting?  prepare individual    technical area                    meeting schedule
                             self-introductions,   and provide a                     and key project
                             consolidate the       short summary of                  requirements.
                             client-question list, findings before                   
                             and confirm the first the next meeting.                 
                             client meeting.                                         

  7           What's Next    Conduct preliminary   Assign individual Individual      Final technical
                             technical             research tasks,   owners to be    direction depends
                             investigation and     confirm the       confirmed by    on clarification
                             prepare for the first client meeting,   the team.       of the project
                             client meeting.       and refine the                    scope and
                                                   proposed                          deliverables with
                                                   technical                         the client.
                                                   pipeline after                    
                                                   receiving client                  
                                                   feedback.                         

  ...         .....                                                                  
  ----------------------------------------------------------------------------------------------------

## Main Discussions

-   The team discussed the overall objective of PG1 and agreed that the
    project focuses on generating reusable fingerspelling assets rather
    than full sign-language translation.
-   The team proposed a preliminary pipeline: Video/Image → 2D Hand
    Keypoints → 3D Hand Pose → Standardised Representation → Rendering →
    Final Assets.
-   MediaPipe Hands and its 21 hand landmarks were discussed as a
    possible approach for representing hand poses.
-   A preliminary team structure of three sub-teams was discussed: pose
    extraction, pose standardisation/letter mapping, and final asset
    rendering.
-   The team identified several requirements that need to be clarified
    with the client, including final deliverables, dataset details,
    supported sign languages, minimum requirements, accuracy criteria,
    verification, licensing, costs, and acceptance criteria.
-   The team discussed preparing individual self-introductions and
    technical research before the first client meeting.

## Key Takeaways

-   The preliminary technical pipeline is Video/Image → 2D Hand
    Keypoints → 3D Hand Pose → Standardised Representation → Rendering →
    Final Assets.

-   A standardised 3D hand pose will be investigated as the intermediate
    representation between input processing and asset generation.

-   The proposed technical pipeline and team structure are preliminary
    and may be updated after the first client meeting.

-   The first client meeting should clarify the project scope, final
    deliverables, dataset, success criteria, verification process,
    licensing, and acceptance process.

-   Team members should begin preliminary technical investigation and
    prepare for the client meeting. \## What Happened

-   This was the first formal group meeting; therefore, there were no
    action items carried over from previous meeting minutes.

-   Team members had reviewed the PG1 project description before the
    meeting.

-   Preliminary research and discussion were conducted to establish an
    initial technical direction for the project.

-   A list of key questions for the first client meeting was identified.
    \## What's Next

-   KEJA is responsible for following up with Joss and confirming the
    time of the first client meeting. Deliverable: confirmed client
    meeting schedule shared with the team.

-   Each team member is responsible for preparing a short
    self-introduction covering their name, academic background, and
    relevant technical experience. Deliverable: a 30--60 second
    self-introduction ready before the client meeting.

-   Each team member is responsible for reviewing the shared project and
    technical materials and exploring at least one relevant technology.
    Deliverable: preliminary findings to be discussed at the next group
    meeting.

-   TBD team member is responsible for consolidating the questions
    identified during this meeting. Deliverable: a structured
    client-question list covering deliverables, scope, dataset,
    priorities, accuracy, verification, licensing, costs, and acceptance
    criteria before the client meeting.

## Individual Progress Report

Name: Yushu Lu

Student ID: 560281259

Goals Review the PG1 project description, understand the overall project
objective and proposed technical pipeline, and identify relevant
technologies that could be used for hand pose estimation and
fingerspelling asset generation.

Progress Made Reviewed the PG1 project description and participated in
the first group meeting. Developed an understanding of the proposed
pipeline: Video/Image → 2D Hand Keypoints → 3D Hand Pose → Standardised
Representation → Rendering → Final Assets. I also gained a preliminary
understanding of MediaPipe Hands and the use of 21 hand landmarks for
representing hand poses. The initial goal has been partially satisfied,
and further technical investigation is required.

Blockers to Progress/Issues The final project scope, dataset format,
required sign languages, expected deliverables, accuracy criteria, and
verification process have not yet been confirmed by the client. These
uncertainties limit detailed technical decisions and implementation
planning.

Name: Junyang Chen

Student ID: 550633565

### Goals

1.  Read and familiarise with the COMP5615 project development manual
    (Fingerspelling Asset Pipeline) and overall system architecture.

2.  Review and understand the key technical components and model
    requirements for our group's assigned pipeline stage.

3.  Coordinate with team members to ensure alignment on the shared 3D
    JSON data format and modular interface specifications.

### Progress Made

1.  Project & Workflow Familiarisation: Successfully reviewed the
    project documentation. Understood the overall 2-pass 3D
    architecture, including the video-to-3D pose pipeline, letter
    recognition, canonical pose library, asset generation, and QA
    feedback loop.

2.  Technical Exploration: Researched and gained a clear understanding
    of the target tech stack and model choices (e.g.,
    MediaPipe/WiLoR/HaMeR for pose estimation, MANO/LibHand for standard
    hand representations, Blender/PyTorch3D/ControlNet for asset
    rendering).

3.  Interface Alignment: Examined the proposed sample_contract data
    schema (e.g., 21-keypoint 2D/3D joint formats, confidence scores,
    and JSON structure) to prepare for non-blocking parallel
    development.

4.  Goal Status: Satisfied. Acquired a solid background understanding of
    the project scope, technical requirements, and interface agreements.

### Blockers to Progress/Issues

None currently. Awaiting final group confirmation on individual module
assignments and initial baseline setups.

Name: Donghai Yin

Student ID: 550311401

### Goals

Understand the project scope and technical requirements.

Learn the XP Programmer role.

Participate in initial project planning and technical research.

### Progress Made

Reviewed the project description and main technical workflow.

Researched possible technologies such as MediaPipe and pretrained 3D
hand pose models.

Participated in group discussions about scope, technical approaches and
roles.

### Blockers / Issues

No specific implementation task was assigned this week.

Some technical requirements still need to be confirmed with the client.

Name: Kaiyi Cao

Student ID: 550576310

### Goals

My goals for next week are to:

Define the final project acceptance criteria with the team and client.

Establish clear project milestones based on the acceptance criteria.

Break down the project into manageable tasks.

Allocate responsibilities among team members according to their XP roles
and technical strengths.

Record the agreed milestones and task assignments in the project
repository.

### Progress Made

This week, I completed the following work:

Prepared the initial project plan, including the objectives, timeline,
roles, user stories, methodology, milestones, and deliverables.

Documented the team's development workflow to support consistent
collaboration, task tracking, testing, and integration.

Developed the XP team development handbook, covering XP values, roles,
user stories, engineering tasks, iteration planning, and the Definition
of Done.

Developed the 3D Hand tool for visualising and inspecting
three-dimensional hand poses.

Conducted technical analysis of the proposed project pipeline, including
2D and 3D pose processing, canonical pose representation, asset
generation, quality assurance, and system integration.

Updated the project plan to include the Week 1 client consultation
milestone and the Week 8 demonstrable prototype milestone.

Added the initial plan to the team's GitHub repository.

### Blockers / Issues

No specific implementation task was formally assigned to me this week.

The final project scope and acceptance criteria still need to be
confirmed with the client.

Some technical requirements, data availability, and expected prototype
features remain unclear.

The team cannot finalise milestones and detailed task allocation until
these requirements are confirmed.

The current technical plan may need to be adjusted after the first
client consultation.

Name: Yueyi Song

Student ID: 550485610

### Goals

-   Understand the project scope and expected deliverables.

-   Identify the main technical requirements and possible tools.

-   Prepare questions for the client meeting.

### Progress Made

I reviewed the project description and developed a clearer understanding
of the proposed pipeline: video input → pose extraction → illustration
generation → pose verification → final asset. I prepared questions about
the provided dataset, target languages, processing speed, accuracy
requirements, AI-generation tools, APIs and the expected output format.

Blockers to Progress / Issues

Several requirements still need clarification from the client:

-   What exactly does the provided dataset contain?

-   Does the system only process individual letters, or also words?

-   Are all five sign languages required for the final delivery?

-   What accuracy level or evaluation metric is expected?

-   Does SMP have a preferred AI-generation tool or API?

-   Are there restrictions on using cloud services with signer videos?

Name: Kejia Cao

Student ID: 560023062

### Goals

To gain a better understanding of the project requirements and identify
the main technical challenges of Project PG1.

To analyse the expeted technology stack and investigate potential
approaches for implementing the proposed pipeline.

To prepare for the initial communication with the client by reviewing
the project scope, possible deliverables, and discussion points.

### Progress Made

Reviewed and analysed the project description of Project PG1:
Depth-Disambiguated Fingerspelling Synthesis: A Pose-Verified Pipeline
for Multilingual Sign Language Assets.

Investigated the key challenges of the project, including 3D hand pose
reconstruction, pose verification, AI-assisted generation, and static
representation of dynamic fingerspelling.

Conducted preliminary research on relevant technologies and potential
technical approaches, including computer vision, hand pose estimation,
generative AI, and data processing pipelines.

Prepared initial notes regarding possible project workflow, technical
requirements, and questions to clarify with the client during the first
meeting.

Contacted the client team to arrange the initial client meeting and am
currently waiting for further confirmation.

### Blockers / Issues

The main blocker is that the initial client meeting has not been
confirmed yet. The client informed us that they were still finalising
the allocation process internally, and we are currently waiting for
further communication from the project sponsor.

Some project requirements, priorities, available datasets, and expected
technical scope still need to be clarified with the client before
detailed implementation planning can begin.

Further decisions regarding the specific technologies, models, and
implementation scope will depend on the discussion with the client.
