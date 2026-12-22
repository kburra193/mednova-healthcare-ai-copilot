# 07 – Architecture

> **PROPOSED design. Nothing is built or deployed.** MedNova is fictional and data is synthetic. External systems (Epic Clarity, Snowflake, SharePoint, Qlik, ServiceNow) are **simulated**. The AWS section is a **proposed** deployment that is not provisioned and not required for the learning build, which runs locally.

## 1. End-to-End Architecture

```mermaid
flowchart TB
    subgraph Users
        A[Analyst]
        S[Senior Approver]
        M[Manager / Compliance]
    end

    subgraph Frontend["Frontend (proposed: React + TypeScript)"]
        UI[Work queue, case view, approval screen, dashboard]
    end

    subgraph Backend["Backend (proposed: FastAPI)"]
        API[REST API + auth + RBAC]
        WF[Workflow service]
        AUD[(Audit log)]
    end

    subgraph Agents["Agent layer (proposed: LangGraph)"]
        ORCH[Master Orchestrator]
        SUP[Healthcare Domain Supervisor]
        CL[Claims Agent]
        PP[Payer Policy Agent]
        DA[Denial Analysis Agent]
        AP[Appeal Drafting Agent]
        VA[Validation Agent]
    end

    subgraph Models["Models (proposed, local)"]
        LLM[Ollama LLM]
        EMB[Local embeddings]
        XGB[XGBoost pre-submission denial-risk model]
    end

    subgraph Tools["Tool layer (proposed: MCP servers)"]
        T1[Claims query tools]
        T2[Policy search tool]
        T3[Ticket tool]
        T4[Metrics export tool]
    end

    subgraph Data["Data (synthetic)"]
        DB[(SQLite)]
        VS[(ChromaDB)]
        DOCS[Policy documents]
    end

    subgraph Sim["Simulated enterprise systems"]
        CLR[Epic Clarity sim]
        SNF[Snowflake sim]
        SPT[SharePoint sim]
        QLK[Qlik sim]
        SNW[ServiceNow sim]
    end

    A --> UI
    S --> UI
    M --> UI
    UI --> API
    API --> WF --> ORCH
    API --> AUD
    ORCH --> SUP
    SUP --> CL & PP & DA & AP & VA
    CL & PP & DA & AP & VA --> LLM
    DA --> XGB
    PP --> EMB
    CL --> T1
    PP --> T2
    ORCH --> T3
    ORCH --> T4
    T1 --> DB
    T1 -.-> CLR
    T1 -.-> SNF
    T2 --> VS
    T2 -.-> SPT
    VS --- DOCS
    T3 -.-> SNW
    T4 -.-> QLK
```

Solid lines are in the proposed build. Dotted lines go to simulated systems through adapters.

## 2. Data Flow

```mermaid
flowchart LR
    G[Synthetic data generator] --> DB[(SQLite: claims, denials)]
    G --> D[Policy docs]
    D --> CH[Chunk + metadata]
    CH --> EM[Local embeddings]
    EM --> VS[(ChromaDB)]
    DB --> FE[Feature build]
    FE --> TR[XGBoost training]
    TR --> MD[(Model artifact + version)]

    CASE[Denial case opened] --> Q1[Query claim data]
    Q1 --> DB
    CASE --> Q2[Retrieve policy]
    Q2 --> VS
    CASE --> PR[Look up pre-submission denial risk score and drivers]
    PR --> MD
    Q1 & Q2 & PR --> DR[Draft appeal]
    DR --> VAL[Validate]
    VAL --> HUM[Human approval]
    HUM --> TK[Update simulated ticket]
    HUM --> LOG[(Audit log)]
    TK --> KPI[Metrics feed to simulated Qlik]
```

## 3. Agent Workflow

```mermaid
sequenceDiagram
    participant U as Analyst
    participant O as Orchestrator
    participant S as Domain Supervisor
    participant C as Claims Agent
    participant D as Denial Analysis Agent
    participant P as Payer Policy Agent
    participant A as Appeal Drafting Agent
    participant V as Validation Agent
    participant H as Human Approver

    U->>O: Open denial case
    O->>S: Route to revenue-cycle workflow
    S->>C: Fetch claim and clinical facts
    C-->>S: Facts (with source IDs)
    S->>D: Categorise denial, fetch pre-submission risk score
    D-->>S: Category, risk score at submission, rationale
    alt Not appealable (for example coding error)
        S-->>U: Recommend correct and resubmit
    else Appealable
        S->>P: Retrieve policy for payer, date, reason
        P-->>S: Cited passages
        S->>A: Draft appeal
        A-->>S: Draft with citations
        S->>V: Validate draft
        alt Fails validation
            V-->>A: Issues to fix (bounded retries)
        else Passes
            V-->>S: Validation report
            S-->>U: Draft for review
            U->>H: Submit for approval
        end
    end
```

The supervisor sets a **maximum number of retries and steps** per run so the loop cannot run unbounded.

## 4. Human Approval Flow

```mermaid
stateDiagram-v2
    [*] --> Drafted
    Drafted --> Validated: validation passes
    Drafted --> NeedsFix: validation fails
    NeedsFix --> Drafted: revise (bounded)
    NeedsFix --> Escalated: retries exhausted
    Validated --> PendingApproval: analyst submits
    PendingApproval --> Approved: approver (not author) approves
    PendingApproval --> Rejected: approver rejects with reason
    PendingApproval --> Drafted: sent back for edits
    Approved --> PendingApproval: content edited (approval reset)
    Approved --> Submitted: authorised manual submission
    Rejected --> Drafted: analyst revises
    Escalated --> PendingApproval: senior review
    Submitted --> [*]
```

"Submitted" in this project means a simulated hand-off. No real payer is contacted.

## 5. Proposed AWS Deployment (NOT deployed)

This diagram shows how the system **could** run in production. It is a design exercise. No AWS account, resources or costs exist for this project.

```mermaid
flowchart TB
    U[Users] --> CF[CloudFront + WAF]
    CF --> S3[S3: static React app]
    CF --> ALB[Application Load Balancer]

    subgraph VPC["VPC (private subnets)"]
        ALB --> ECS[ECS Fargate: FastAPI + agents]
        ECS --> RDS[(RDS PostgreSQL)]
        ECS --> VDB[(Vector store: OpenSearch or pgvector)]
        ECS --> BED[Model hosting: Bedrock or SageMaker endpoint]
        ECS --> SQS[SQS: async jobs]
        SQS --> WRK[ECS worker tasks]
        ECS --> SM[Secrets Manager]
        ECS --> CW[CloudWatch logs + metrics]
        ECS --> S3D[S3: policy docs, artifacts]
    end

    COG[Cognito / SSO] --> CF
    ECS -.-> EXT[Client systems via PrivateLink / VPN]
    CT[CloudTrail] --- VPC
    KMS[KMS keys] --- RDS
    KMS --- S3D
```

Production considerations (proposed): a signed BAA with the cloud provider for real PHI, private networking, encryption with customer-managed keys, centralized logs, infrastructure as code, and separate dev/test/prod accounts. None of this applies to the synthetic learning build.

## 6. Architecture Decisions and Trade-offs

| # | Decision | Alternatives | Why (proposed) | Trade-off / risk |
|---|---|---|---|---|
| AD-01 | **Multi-agent graph** with orchestrator and supervisor | One large prompt; a single agent with many tools | Clear roles, testable parts, bounded permissions | More complexity, latency and cost. May be over-engineered. We will compare against a simpler baseline. |
| AD-02 | **LangGraph** for orchestration | Plain Python state machine, other frameworks | Explicit state, cycles and checkpoints suit human-in-the-loop | Framework lock-in and learning curve |
| AD-03 | **Local models (Ollama, local embeddings)** | Hosted APIs | No data leaves the machine, no cost, offline learning | Weaker quality and slower than frontier hosted models, and hardware-dependent |
| AD-04 | **ChromaDB** for vectors | pgvector, OpenSearch | Easy local setup | Not a production-scale choice. Migration needed later. |
| AD-05 | **SQLite** for structured data | PostgreSQL | Zero setup for learning | Single-writer limits, so production would use PostgreSQL. SQLAlchemy keeps a migration path. |
| AD-06 | **XGBoost** for pre-submission denial risk prediction (features from `claim_features` only) | Logistic regression, neural nets, LLM judgement | Strong on tabular data, interpretable via feature importance | On synthetic data it learns our generator rules, so it demonstrates the method, not real predictive power. It predicts denial, not appeal success, which would need real appeal history. |
| AD-07 | **MCP** for tool access | Direct function calls | Standard interface, central permissioning and logging | Added indirection and a new security surface |
| AD-08 | **Mandatory human approval, no auto-submit** | Auto-submit for high-confidence cases | Regulatory and financial risk, trust | Slower throughput. May be revisited with evidence. |
| AD-09 | **Adapters for every external system** | Calling mocks directly | Swapping simulated for real systems later is contained | Extra code now |
| AD-10 | **Validation agent separate from drafting agent** | Self-check in the same prompt | Independent check, easier to test | Extra cost and latency. Both can share a blind spot if they use the same model. |
| AD-11 | **Append-only audit log** | Application logs only | Compliance and debugging | Storage and design effort |
| AD-12 | **Containerised with Docker, CI/CD later** | Manual runs | Reproducible builds | Setup effort |

## 7. Open Architecture Questions

- Is the multi-agent structure worth its cost over a single-agent or workflow design? An early evaluation will decide.
- What hardware is needed to run the local model fast enough for the latency targets?
- Which parts would move to hosted models in a real engagement, and under what data agreements?
