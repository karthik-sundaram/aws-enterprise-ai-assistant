Active: [Phase 03A](phases/phase-03.md) — local validation and first CDK synthesis for the hosted Strands/AgentCore application.
Next: Phase 03B — Docker/ECR packaging and custom VPC/private networking, after Phase 03A local checks and authorized live deployment evidence.
Blocker: Phase 03A is not verified complete until targeted tests, ARM64 artifact inspection and CDK synthesis pass; live runtime evidence is required before claiming deployed behavior.

# Capabilities

Owner identifies the responsible workstream. Foundation evidence is recorded in the phase; planned rows link to their approved seed until assigned a phase. Verified requires the named observable result, not merely code.

| ID | Capability / required evidence | Milestone | Owner | Status | Evidence or decision |
|---|---|---|---|---|---|
| FND-01 | Fresh-session handoff from Git; reconstruct scope and next action | Foundation | FND | Verified | [Repository-only resume](phases/phase-00.md#repository-only-resume) |
| FND-02 | Index-only lint, format and offline tests; demonstrate on unborn branch | Foundation | FND | Verified | [Foundation evidence](phases/phase-00.md#foundation-verification) |
| FND-03 | Bedrock staged reviewer; live synthetic structured responses | Foundation | FND | Verified | [Nova 2 Lite verification](phases/phase-00.md#a01-verification) |
| FND-04 | Human-reviewed write and hook retry; disposable Git evidence | Foundation | FND | Verified | [Enforcement verification](phases/phase-00.md#enforcement-verification) |
| FND-05 | Whole-phase acceptance reconciliation; missing criterion detected | Foundation | FND | Verified | [Foundation evidence](phases/phase-00.md#foundation-verification) and [live audit](phases/phase-00.md#close-audit) |
| CHAT-01 | Bedrock Converse CLI | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-02 | Streaming with TTFT, latency, stop reasons and token accounting | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-03 | Explicit session history and reset | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-04 | Bounded timeouts and offline conversation tests | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-05 | Native tool calling | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-06 | Strands integration | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-07 | Polished UI | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-08 | Direct PDF chat | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| CHAT-09 | Direct image chat | V1 | CHAT | Planned | [Basis](phases/phase-00.md) |
| ING-01 | S3 events and EventBridge routing | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-02 | Lambda and queue workers | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-03 | Step Functions orchestration | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-04 | OCR with Textract | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-05 | Bedrock Data Automation | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-06 | Native and scanned PDF ingestion | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-07 | Office document ingestion | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-08 | CSV and JSON ingestion | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-09 | HTML and Markdown ingestion | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-10 | Images and table extraction | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-11 | Metadata and deduplication | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-12 | Version tracking, updates and deletes | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| ING-13 | Failure recovery | V1 | ING | Planned | [Basis](phases/phase-00.md) |
| RAG-01 | Chunking evaluation | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-02 | Embeddings | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-03 | Managed Knowledge Bases vs custom pipelines | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-04 | S3 Vectors | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-05 | OpenSearch | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-06 | pgvector | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-07 | Semantic search | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-08 | Hybrid search with BM25 and fusion | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-09 | Reranking | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-10 | Query rewriting | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-11 | Grounding and citations | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-12 | Multimodal retrieval | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| RAG-13 | GraphRAG | V1 | RAG | Planned | [Basis](phases/phase-00.md) |
| AGT-01 | Web research with citations | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-02 | Multi-agent orchestration | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-03 | Compare LangGraph, Bedrock agents and managed harnesses | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-04 | Budgets and parallelism | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-05 | Handoffs and approvals | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-06 | Durable execution | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-07 | A2A | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-08 | MCP | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-09 | Skills and runbooks | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-10 | AgentCore Gateway | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-11 | AgentCore Browser | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-12 | Code Interpreter | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| AGT-13 | AgentCore deployment | V1 | AGT | Planned | [Basis](phases/phase-00.md) |
| SQL-01 | NL2SQL | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-02 | Athena and Glue | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-03 | PostgreSQL | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-04 | SQL validation and query limits | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-05 | Certified operations | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-06 | Semantic layers | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-07 | Analytical playbooks | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| SQL-08 | Charts | V1 | SQL | Planned | [Basis](phases/phase-00.md) |
| MEM-01 | Sliding windows and token trimming | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-02 | Rolling compaction | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-03 | Recursive compaction | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-04 | Selective compaction | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-05 | Structured compaction | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-06 | Result pruning and context budgets | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-07 | AgentCore Memory | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-08 | Preference memory | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-09 | Semantic memory | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-10 | Episodic memory | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-11 | Procedural memory | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| MEM-12 | Expiration and conflict resolution | V2 | MEM | Planned | [Basis](phases/phase-00.md) |
| CACHE-01 | Prompt cache | V2 | CACHE | Planned | [Basis](phases/phase-00.md) |
| CACHE-02 | Response cache | V2 | CACHE | Planned | [Basis](phases/phase-00.md) |
| CACHE-03 | Semantic cache | V2 | CACHE | Planned | [Basis](phases/phase-00.md) |
| CACHE-04 | Retrieval cache | V2 | CACHE | Planned | [Basis](phases/phase-00.md) |
| CACHE-05 | Invalidation and tenant keys | V2 | CACHE | Planned | [Basis](phases/phase-00.md) |
| ROUTE-01 | SageMaker classifier training | V2 | ROUTE | Planned | [Basis](phases/phase-00.md) |
| ROUTE-02 | SLM training | V2 | ROUTE | Planned | [Basis](phases/phase-00.md) |
| ROUTE-03 | Routing and calibration | V2 | ROUTE | Planned | [Basis](phases/phase-00.md) |
| ROUTE-04 | Deployment options and registry | V2 | ROUTE | Planned | [Basis](phases/phase-00.md) |
| ROUTE-05 | Monitoring and retraining | V2 | ROUTE | Planned | [Basis](phases/phase-00.md) |
| SEC-01 | IAM and Cognito identity | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-02 | OAuth and AgentCore Identity | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-03 | AgentCore Policy | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-04 | Role and attribute controls | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-05 | Session isolation | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-06 | RAG isolation | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-07 | SQL isolation | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-08 | Cache and memory isolation | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-09 | Guardrails and injection resistance | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-10 | Privacy and secrets | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-11 | Encryption and network boundaries | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| SEC-12 | Audit | V3 | SEC | Planned | [Basis](phases/phase-00.md) |
| OPS-01 | CloudWatch and AgentCore Observability | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-02 | OpenTelemetry and ADOT | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-03 | X-Ray and Application Signals | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-04 | Arize-style traces | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-05 | TTFT, TPOT and latency percentiles | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-06 | Cost, throughput and concurrency | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-07 | Cancellation | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-08 | Inference profiles and fallbacks | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-09 | AgentCore Evaluations | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-10 | Retrieval and grounding evaluations | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-11 | Tool and SQL evaluations | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-12 | Task completion, memory and isolation evaluations | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-13 | Regression suites | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-14 | Repeated judges and confidence intervals | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-15 | pass@k and pass^k | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-16 | CDK and deployment pipelines | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-17 | Environment promotion and rollback | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-18 | Recovery and load testing | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-19 | Model adaptation | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-20 | Voice | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
| OPS-21 | Deep research | V4 | OPS | Planned | [Basis](phases/phase-00.md) |
