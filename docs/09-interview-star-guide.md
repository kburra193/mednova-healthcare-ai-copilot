# 09 – Interview Study Guide (STAR)

> **Honesty note.** This is a learning project with a fictional client, synthetic data and simulated integrations. In an interview, say so plainly. Describe what you **designed, built and measured** and do not claim business results, production deployments or real client outcomes. The planned parts are described as planned. Fill in measured numbers only after you have real ones.

## 1. The Project in Plain Language

Hospitals send bills (claims) to insurance companies. Insurers sometimes refuse to pay (a denial). A hospital can often win the money back by sending an appeal letter that cites the insurer's own rules. Writing these appeals is slow, careful work.

MedNova Health is a made-up five-hospital network used for this exercise. We assume 50,000 claims a month, about 5,000 denials and 25 analysts. These numbers are assumptions. The project designs an AI copilot that helps an analyst:

1. See which denials matter most.
2. Understand why a claim was denied.
3. Find the insurer's relevant rule.
4. Draft an appeal that cites that rule.
5. Check the draft for mistakes.
6. Hand it to a human who approves it. The AI never submits anything by itself.

**Jargon in one line each**
- **LLM:** a model that generates text.
- **RAG:** the model looks up documents first, then answers from them, with citations.
- **Embedding / vector database:** text turned into numbers so similar meanings can be found quickly.
- **Agent:** an LLM that can choose and call tools.
- **Multi-agent:** several agents with different jobs, coordinated by an orchestrator.
- **MCP:** a standard way to plug tools into AI agents.
- **XGBoost:** a strong algorithm for predicting from table data.
- **Precision / recall:** of the things I flagged, how many were right, and of the things I should have flagged, how many did I find.
- **Groundedness:** the answer is supported by the source text.
- **Human-in-the-loop:** a person must approve key actions.

## 2. STAR Stories

STAR means **S**ituation, **T**ask, **A**ction, **R**esult. Each story below is written about the design work. The **Result** lines describe what the work produced, which is documents and designs for now. When later phases run, replace them with measured numbers from doc 06 and label them as measured on synthetic data.

### Story 1 – Framing an enterprise AI problem
- **Situation:** A fictional hospital network (assumed 5,000 denials a month, 25 analysts) loses time and revenue on manual denial work.
- **Task:** As the consultant, turn a vague "use AI for denials" goal into a scoped, testable plan.
- **Action:** I documented the client profile and labelled every figure as an assumption. I mapped the assumed workflow, stakeholders and ten pain points, and wrote 41 discovery questions to validate it all before choosing any technology.
- **Result:** A documented problem definition and discovery plan that separates assumptions from facts. No business impact is claimed, because none has been measured.

### Story 2 – Designing for safety with human approval
- **Situation:** Appeals are regulated, financial documents. A wrong or invented citation could create compliance risk.
- **Task:** Design the system so AI assists but cannot cause harm on its own.
- **Action:** I specified that nothing is submitted without human approval, the author cannot approve their own draft, any edit resets approval, and a separate validation step checks every citation against retrieved sources. I defined these as acceptance criteria and hard evaluation gates.
- **Result:** A set of testable approval and security requirements (HA-01 to HA-08, SEC-01 to SEC-11). They are designed but not yet implemented or measured.

### Story 3 – Choosing an architecture and weighing trade-offs
- **Situation:** A multi-agent system is fashionable but may add complexity and cost without benefit.
- **Task:** Decide the architecture and justify it.
- **Action:** I recorded 12 architecture decisions with alternatives and trade-offs. I planned to build incrementally from a single drafting workflow and add agents only if measured results improve over the simpler version.
- **Result:** A decision log and a plan that treats the multi-agent design as a hypothesis to be tested.

### Story 4 – Planning honest evaluation
- **Situation:** With synthetic data it is easy to produce impressive but meaningless metrics.
- **Task:** Define how success would be judged without overstating results.
- **Action:** I defined business, ML, RAG, agent, latency and failure-handling metrics. I kept "proposed target" and "measured" in separate columns, required baselines, and noted that rule-generated synthetic labels mean a model learns the generator, not the real world.
- **Result:** An evaluation strategy with 15 initial test cases and an empty results table that stays empty until real measurements exist.

### Story 5 – Integrating enterprise systems safely (simulated)
- **Situation:** Real hospitals have Epic, a data warehouse, document stores, BI tools and ITSM systems.
- **Task:** Show how the copilot would fit in without having access to real systems.
- **Action:** I designed adapter interfaces and local simulations of Epic Clarity, Snowflake, SharePoint, Qlik and ServiceNow, including failure modes such as timeouts and malformed responses.
- **Result:** An integration design where simulated parts can be swapped for real ones later. I would say clearly that these are simulations.

## 3. Likely Interview Questions and Answers

Answers are short, sensible starting points. Adapt them to what you actually built.

### Project and consulting

**Q1. Walk me through this project.**
A fictional hospital network needs help working denied insurance claims. I scoped the problem, documented assumptions and discovery questions, then designed a copilot that triages denials, finds payer policy through RAG, drafts cited appeals, validates them and requires human approval. I was explicit that the data is synthetic and the integrations are simulated.

**Q2. How did you handle not having a real client or real data?**
I labelled every figure as an assumption, generated synthetic data with a fixed seed, and avoided claiming real-world results. The limits are that models learn our generator, not reality, so I treat the project as proof of method, not proof of impact.

**Q3. How do you decide whether AI is the right solution?**
I start from the problem and a baseline. Some denials just need a rule, such as coding errors that should be corrected and resubmitted. I use AI where language understanding or retrieval is needed, and I compare against simpler approaches before adding complexity.

**Q4. How would you measure business value?**
Analyst time per appeal, appeals filed before the deadline, overturn rate, and compliance pass rate, each compared with a baseline measured before the pilot. Without a baseline I would not claim improvement.

**Q5. How do you handle stakeholder concerns, such as analysts fearing replacement?**
Position the tool as an assistant that removes drudgery. Involve analysts in design and evaluation, show sources so they can verify, and let them edit and reject. Track their feedback as evaluation data.

### RAG

**Q6. Why RAG instead of fine-tuning?**
Policies change often and we need citations. RAG lets us update documents without retraining and show where each statement came from. Fine-tuning is better for style or behaviour than for facts that change.

**Q7. How do you evaluate a RAG system?**
Separately for retrieval (Recall@k, Precision@k, MRR, wrong-version rate) and generation (groundedness, citation accuracy, abstention). I build a labelled question set, and I check any LLM judge against human labels.

**Q8. What are common RAG failure modes?**
Wrong chunk boundaries, outdated documents, wrong payer, retrieval of near-duplicates, hallucinated citations, and prompt injection inside documents. Mitigations include metadata filters, effective-date logic, citation checking, and treating retrieved text as data.

**Q9. How do you stop hallucinated citations?**
A validation step maps every citation to a retrieved chunk and rejects anything unmatched. Hallucinated-citation rate is a hard gate that must be zero. The model is instructed to abstain when evidence is missing.

**Q10. How do you chunk documents?**
By section, preserving headings and some overlap, with metadata for payer, version and effective date. I test chunk size by measuring retrieval, not by guessing.

### Agents and MCP

**Q11. When would you use multiple agents rather than one?**
When roles need different tools, permissions or tests. The cost is latency, complexity and error compounding. So I start with one workflow and add agents only if measured quality improves.

**Q12. What does MCP give you?**
A standard interface for tools, so the tool definitions, permissions and logging live in one place and tools are reusable across agents. The risk is a new attack surface, because tool descriptions and outputs are untrusted input.

**Q13. How do you evaluate agents?**
Tool selection accuracy, argument accuracy, task completion, routing accuracy, redundant calls, and guardrail adherence, on scripted test cases with expected tool traces.

**Q14. How do you prevent infinite loops or runaway cost?**
Maximum steps and retries per run, timeouts, token budgets, and escalation to a human when limits are reached.

**Q15. How do you protect against prompt injection?**
Treat all retrieved and user-supplied text as untrusted data, keep instructions separate, give agents least-privilege tools, validate outputs, and test with seeded injected documents.

### ML

**Q16. Why XGBoost?**
It performs well on tabular data, trains fast and gives feature importance. I would compare it against logistic regression as a baseline.

**Q17. Precision versus recall here?**
Our model scores a claim before submission for its risk of being denied. Low precision means staff waste time reviewing claims that would have been paid. Low recall means preventable denials slip through. I pick the threshold by estimating the cost of each error and report both.

**Q18. What is the risk of using synthetic data for ML?**
The labels come from our own rules, so the model learns those rules and leakage is easy. The metrics show the pipeline works. They do not show real predictive power. I say that explicitly.

**Q19. How do you check a model is calibrated?**
Reliability curves and Brier score. If it says 30% denial risk, about 30% of those claims should actually be denied, since staff will use that number to decide what to review.

### Evaluation and quality

**Q20. How do you evaluate an LLM system without ground truth?**
Build a small, carefully labelled set, use human review on samples, use LLM judges only after validating them, track regressions between versions, and keep a held-out set.

**Q21. What are your hard gates?**
Zero approval-bypass paths, zero hallucinated citations in the test set, and all red-team injection cases blocked. Any failure blocks a release.

**Q22. How do you handle failures gracefully?**
Retries with limits, schema validation, fallback to manual work, queued updates for failed integrations, and an audit entry for every failure.

### Security, compliance and architecture

**Q23. How would you handle PHI?**
Not applicable in this project, since the data is synthetic, but I design as if it were present: access control, encryption, minimal data in prompts, local or contractually covered models, audit logs, and a compliance review. Real PHI would need legal agreements first.

**Q24. Why local models?**
Privacy, cost and learning. The trade-off is lower quality and slower speed than hosted frontier models. In production I would evaluate hosted options under proper data agreements.

**Q25. Why SQLite and ChromaDB if they are not production grade?**
They are chosen to make a local learning build easy. Interfaces and SQLAlchemy keep a path to PostgreSQL and a production vector store.

**Q26. How would this run on AWS?**
Proposed, not deployed: React on S3 and CloudFront, FastAPI on ECS Fargate behind a load balancer, RDS, a vector store, model hosting through Bedrock or SageMaker, Secrets Manager, KMS, CloudTrail and CloudWatch, with private networking. I would stress it is a design.

**Q27. How would you monitor it in production?**
Traces per workflow, latency, error and cost metrics, retrieval and groundedness sampling, approval and edit rates, and drift checks on the model inputs.

**Q28. How do you deal with changing payer policies?**
Version documents with effective dates, re-index on change, filter by date of service, and flag conflicts to a human.

**Q29. What would you do differently with a real client?**
Run real discovery, measure baselines first, start with a narrow pilot such as one payer and one denial type, get compliance sign-off early and involve analysts in evaluation.

**Q30. What are the limitations of your project?**
Synthetic data, simulated integrations, local models, no real users, and no measured business impact. I would present it as a well-reasoned design and a learning build, not as a deployed product.

## 4. Practice Checklist

- [ ] Explain the project in 60 seconds without jargon.
- [ ] State three assumptions and why they are assumptions.
- [ ] Draw the architecture from memory.
- [ ] Explain one trade-off you made and the alternative.
- [ ] Explain the difference between *proposed target* and *measured result*.
- [ ] Explain why human approval is mandatory.
- [ ] Say what is simulated, what is planned and what is built, accurately for the current phase.
