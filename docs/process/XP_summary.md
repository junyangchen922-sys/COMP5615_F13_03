# Extreme Programming (XP) Roles Summary

## 1. What is XP?

Extreme Programming (XP) is an agile software development method that focuses on fast feedback, close customer collaboration, frequent delivery, simple design, continuous testing, and high-quality code. XP is especially useful when requirements may change often, because the team works in short iterations and continuously adjusts priorities based on customer feedback.

XP is not only about programming techniques. It also defines a way for people to work together. Different online resources describe XP roles slightly differently. Some modern summaries focus on four common roles: Customer, Developer, Tracker, and Coach. Earlier XP resources, including descriptions based on *Extreme Programming Explained*, also include Tester, Consultant, and Big Boss or Manager. The following summary combines these views.

## 2. XP Roles, Tasks, and Responsibilities

| XP role | Main tasks | Key responsibilities |
| --- | --- | --- |
| Customer | Writes user stories, sets business priorities, explains requirements, defines acceptance criteria or functional tests, gives feedback after each iteration. | Represents the business/user perspective. The customer decides what the system should do, what should be built next, and how the team knows a story is complete. In XP, the customer should be actively involved rather than distant from the team. |
| Developer / Programmer | Estimates user stories, breaks stories into engineering tasks, writes code, writes and runs unit tests, refactors code, integrates changes frequently. | Turns customer stories into working software. Developers are responsible for technical quality, simple design, collective code ownership, test-driven development, and delivering small increments of value. |
| Tester | Helps the customer express requirements as functional or acceptance tests, implements and runs functional tests, reports test results, tracks whether tests are passing or failing. | Provides feedback about product correctness from the customer perspective. In XP, programmers write unit tests, while the tester focuses more on system-level or functional validation. |
| Tracker | Collects project metrics, checks progress against estimates, monitors velocity, asks team members about progress, notices when the iteration is going off track. | Gives the team factual visibility. The tracker does not command the team, but helps the team understand whether current work is realistic and whether action is needed. |
| Coach | Teaches XP values and practices, observes the team's process, reminds the team to follow XP discipline, helps solve process problems. | Protects and improves the XP process. A coach is especially useful for teams new to XP because they help the team avoid common mistakes and maintain practices such as pairing, testing, refactoring, and planning. |
| Consultant | Provides specialist knowledge when the team lacks a specific technical or domain skill. | Transfers knowledge to the team so that the team can solve the problem and continue independently. The consultant is usually temporary rather than a permanent decision-maker. |
| Big Boss / Manager | Provides resources, attends or schedules important meetings, removes organizational obstacles, communicates with stakeholders, keeps the wider organization informed. | Supports the team without micromanaging technical work. In XP, the manager should create a good environment, handle external constraints, and avoid replacing the customer's priority decisions or the team's technical estimates. |

## 3. Important Observations

### XP separates business and technical responsibility

The Customer decides business value: what features matter, what order they should be delivered in, and what counts as done. Developers decide technical implementation: how to design, code, test, and refactor the system. This separation helps avoid confusion between business priority and technical execution.

### XP roles are responsibilities, not always job titles

One person may perform more than one role, especially in a small team. For example, a developer may also help with tracking metrics. However, some combinations can create problems. For example, combining Customer and Developer may weaken the separation between business decisions and technical work. Combining Tester and Programmer may reduce independent feedback. The team should be careful when one person plays multiple roles.

### Feedback is central to every role

Each role supports feedback in a different way:

- Customers give business feedback through stories, priorities, and acceptance criteria.
- Developers give technical feedback through estimates, unit tests, and working software.
- Testers give quality feedback through functional test results.
- Trackers give planning feedback through progress data.
- Coaches give process feedback by observing how well the team follows XP practices.
- Managers give organizational feedback and remove barriers.

### XP encourages collaboration over command-and-control management

The tracker and manager do not simply tell programmers what to do. Work is guided by customer priorities, team estimates, iteration planning, and visible feedback. This makes XP more collaborative and adaptive than a traditional top-down process.

## 4. Summary

After studying XP roles, our team understand XP as a highly collaborative agile method where each role exists to keep feedback fast and useful. The Customer keeps the team focused on value, Developers produce tested working software, Testers check whether the software satisfies customer expectations, Trackers make progress visible, Coaches protect the XP process, Consultants fill knowledge gaps, and Managers support the team at the organizational level.

The most important lesson is that XP depends on clear responsibility and constant communication. Even when roles are combined in a small team, the team still needs to preserve the purpose of each role: business direction, technical delivery, testing feedback, progress tracking, process coaching, expert support, and organizational support.

## 5. References

- Agile Alliance, "What is Extreme Programming (XP)?": https://agilealliance.org/glossary/xp/
- C2 Wiki, "Extreme Roles": https://c2.com/xp/ExtremeRoles.html
- Extreme Programming Alliance, "Extreme Programming (XP) Roles": https://extremeprogrammingalliance.com/about-extreme-programming-xp/extreme-programming-xp-roles/
- O'Reilly, *Extreme Programming Explained*, Chapter 22 "Roles for People": https://www.oreilly.com/library/view/extreme-programming-explained/0201616416/ch22.html
- *Extreme Programming Perspectives*, "Roles in XP": https://flylib.com/books/en/2.774.1.420/1/
