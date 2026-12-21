# 03 – Discovery Questions

> **Fictional client, synthetic data only.** MedNova Health is invented, and the figures these questions test (5 hospitals, 50,000 claims/month, ~5,000 denials/month, 25 analysts) are **ASSUMPTIONS**. No real client has answered these questions.

Purpose: validate the assumptions in [01-client-profile.md](01-client-profile.md) and [02-business-problem.md](02-business-problem.md), and gather what we need before designing anything.

Since MedNova is fictional, in this exercise we answer these ourselves (with synthetic, documented assumptions) or role-play the answers. Questions marked **[Validates A#]** test a numbered assumption.

## 1. Volume and Scale

1. How many claims are submitted per month, and how does that split across the five hospitals? **[A1, A2]**
2. What is the initial denial rate, overall and by hospital, payer and service line? **[A3]**
3. How much do volumes vary by season or month?
4. How many analysts work denials, versus billing, follow-up or posting? What share of their time goes to denials? **[A4]**
5. Is the team centralized or spread across sites? Are there offshore or outsourced vendors?

## 2. Current Workflow

6. How do denials reach the team (remittance files, portals, letters)? How are they logged and assigned?
7. How are denials triaged, and by what criteria (dollar value, deadline, likelihood of success)?
8. What share of denials is appealed, resubmitted, written off or never worked?
9. What does a typical appeal contain, and how long does it take to prepare?
10. Who reviews appeals before submission? Is review risk-based?
11. How are appeals submitted (portal, fax, mail, electronic)?
12. How are appeal deadlines tracked? How many are missed?

## 3. Denial Characteristics

13. What are the top denial reason codes and categories (medical necessity, authorization, coding, eligibility, timely filing)?
14. Which denials are preventable upstream?
15. Which payers cause the most denials by volume and by dollars?
16. What is the average value of a denied claim, and what is the total dollars at risk?

## 4. Payer Policy

17. How many payers matter, and how do their policies differ?
18. Where do payer policies live (PDFs, portals, contracts)? Who keeps them current?
19. How often do policies change, and how does the team find out?
20. Do contract terms differ from published policy?

## 5. Outcomes and Baselines

21. What are the current overturn rates by payer and denial type?
22. What is the average time from denial to resolution?
23. What does it cost to work one appeal?
24. Which metrics does leadership already track, and which would define success?

## 6. Systems and Data

25. Which EHR, billing, patient accounting and clearinghouse systems are in use?
26. What interfaces exist (APIs, HL7, FHIR, X12 835/837, file drops)?
27. Where is the clinical documentation needed for appeals, and how easy is it to retrieve?
28. How clean and consistent is the denial and claim data?
29. Do historical appeals and outcomes exist in a form usable for learning and evaluation?

## 7. Compliance, Security and Risk

30. What compliance rules govern appeals (HIPAA, false claims, payer contracts)?
31. May PHI be sent to external AI services? What are the hosting and data residency constraints?
32. What audit trail is required for appeals and approvals?
33. What are the approval requirements before submission? Which cases always need a human?
34. What is the tolerance for AI error, and what happens when a bad appeal goes out?

## 8. People and Change

35. How do analysts feel about AI assistance? Who are the champions and skeptics?
36. What training or process change would adoption need?
37. Who owns the process and would own the AI system after launch?

## 9. Scope, Budget and Success

38. Which problem matters most: recovery rate, speed, cost or deadline misses?
39. What would success look like in 6 and 12 months, and what is the budget range?
40. Are there past automation or AI attempts, and what did we learn?
41. What should be explicitly out of scope for a first release?

## Next Step

Once these are answered or documented as synthetic assumptions, we agree the scope and the next phase together. We do not move on until then.
