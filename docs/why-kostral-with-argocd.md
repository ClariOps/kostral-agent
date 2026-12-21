# Argo CD Architectural Gaps (Reference Summary)

> **Context:** Architectural observations for `kostral-agent` regarding live cluster reconciliation and GitOps delivery limitations.

## 3 Core Problems with Argo CD

1. **Blind Trust in Git (No Pre-Deployment Gate)**  
   Argo CD treats any manifest merged into the target Git branch as valid and safe, deploying broken or insecure configurations on the first run without blocking them beforehand.

2. **No Contract-Governed Execution**  
   When rendering charts or running plugins, Argo CD lacks a contract model—it does not verify whether tools stayed read-only, silently mutated manifests, or failed due to a policy violation versus an engine crash.

3. **Loose Tool Gluing Over Solid Foundations**  
   Enforcing security or validation requires bolting on fragile external pieces (CI scripts, `PreSync` jobs, or separate admission controllers), building delivery on assumptions rather than deterministic guarantees.
