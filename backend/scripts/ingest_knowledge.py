"""
Rerunnable: chunks Heet's static background/project facts, embeds them, and
stores them in the `knowledge` collection with source="static". Safe to
rerun any time this info changes — each run deletes its own previous static
chunks (by docId) before re-inserting, so it never duplicates.

Deliberately does NOT import engine.py — importing it would trigger its
module-level `JarvisEngine()` singleton construction (real Gemini
key-validation network calls as an import side effect). The facts below are
hand-kept in sync with engine.py's SYSTEM_PROMPT and
src/components/mc/Systems.tsx's SYSTEMS array instead — update both places
when Heet's background/projects change.

Usage: python scripts/ingest_knowledge.py
"""
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from google import genai

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv()

from rag import _knowledge_collection, embed_text  # noqa: E402

CHUNKS = [
    ("identity", (
        "Heet Chokshi is an AWS DevOps Engineer, AWS Certified, with about "
        "1.5 years of experience, based in Ahmedabad, Gujarat, India. He "
        "designs, deploys and runs cloud infrastructure — VPC and subnet "
        "layouts, EC2, ALB, RDS, ECR and IAM — provisioned with Terraform "
        "and delivered through CI/CD with verification and rollback. He is "
        "looking to move into customer-facing AWS architecture work, "
        "turning requirements into a sound design, and is currently "
        "available for new opportunities. Contact: iamheetchokshi@gmail.com, "
        "+91 90996 66950."
    )),
    ("skills", (
        "Heet's technical skills: AWS & Architecture — EC2, VPC and "
        "subnets, Security Groups and NACLs, ALB and target groups, NAT "
        "Gateway, IAM and OIDC, S3, ECR, RDS with snapshots, Google Cloud "
        "Compute Engine, Linux administration. IaC & Configuration — "
        "Terraform (state management, modules, remote backends), Ansible "
        "(playbooks, roles, inventory). Containers & Orchestration — "
        "Docker multi-stage builds, Kubernetes/k3s (kubectl, Deployments, "
        "Namespaces, ConfigMaps, Services), Traefik ingress. CI/CD — "
        "GitHub Actions with OIDC auth to AWS (no static keys), Jenkins, "
        "Git, automated build/test/deploy with verification and rollback. "
        "Observability — Prometheus, Grafana, Node Exporter, cAdvisor, "
        "Loki/Promtail, alerting and dashboards. AI/LLM — Ollama "
        "self-hosted LLM deployment, LLM guardrails. Networking & Web — "
        "TCP/IP, DNS, load balancing, Nginx reverse proxy and HTTPS "
        "termination, Let's Encrypt/Certbot, REST APIs, Node.js, React.js. "
        "Languages & Databases — Bash, Python, JavaScript, TypeScript, "
        "SQL, PostgreSQL, MongoDB, MySQL."
    )),
    ("certifications-education", (
        "Heet holds two AWS certifications: AWS Certified Cloud "
        "Practitioner (CLF-C02) and AWS Certified AI Practitioner "
        "(AIF-C01). His education is a B.Tech in Computer Science & "
        "Engineering from Indrashil University, Kadi."
    )),
    ("experience-qryx", (
        "Heet's current role: DevOps Engineer (Contract) at QRYX, since "
        "September 2026, based in Ahmedabad. He built a GitHub Actions CD "
        "pipeline for an internal operations platform — unit tests and a "
        "migration check on a throwaway PostgreSQL database, a Docker "
        "image build pushed to Amazon ECR, and deployment using "
        "OIDC-based AWS authentication with no static AWS keys. He added "
        "real release safety to the pipeline: a migration dry-run, an "
        "automatic RDS snapshot before schema changes, post-deployment "
        "verification, a Playwright browser smoke test, automatic "
        "rollback to the previous image on failure, and Slack alerts. He "
        "also develops and deploys full-stack web and mobile applications "
        "for client projects end-to-end, and manages environment "
        "configuration, releases, and production hosting."
    )),
    ("experience-strivedge", (
        "Heet worked as a DevOps Engineer at Strivedge from April 2026 to "
        "September 2026, in Ahmedabad. He provisioned and managed AWS "
        "infrastructure — EC2 instances, security groups, VPC subnets — "
        "across production and staging environments using Terraform, "
        "with remote state and versioned modules enabling reviewable, "
        "incremental changes. He automated server configuration and "
        "deployments with Ansible playbooks covering package "
        "installation, user management, service restarts, and file "
        "distribution. He built and maintained Jenkins pipelines "
        "integrated with Git, triggering automated build, test, and "
        "deploy workflows on every commit, and troubleshot production "
        "incidents using logs and system metrics."
    )),
    ("experience-softedge", (
        "Heet worked as a Software/DevOps Engineer at Softedge Infotech "
        "from July 2025 to April 2026, in Ahmedabad. He provisioned and "
        "administered AWS EC2 environments for multiple production "
        "applications, including instance setup, security groups, and "
        "SSH key management. He configured Nginx reverse proxies routing "
        "traffic to Node.js and Next.js services, with HTTP-to-HTTPS "
        "redirects and TLS termination. He containerized services with "
        "Docker multi-stage builds to reduce image size, and built "
        "GitHub Actions CI/CD pipelines automating build, lint, and "
        "deploy on every merge to main."
    )),
    ("project-ollama-llm-deployment", (
        "Heet deployed a self-hosted LLM using Ollama and integrated it "
        "with a client website in production, with guardrails enabled — "
        "the service runs stably."
    )),
    ("project-k3s-cluster-cryptojacking", (
        "Heet built and operates a production-style self-hosted "
        "Kubernetes (k3s) cluster on Google Cloud Platform from scratch — "
        "this is the real infrastructure behind iamheet.in, which runs on "
        "it with Let's Encrypt SSL via Certbot. The cluster runs a "
        "containerized Jenkins CI/CD pipeline and a full monitoring stack "
        "(Prometheus, Grafana, Node Exporter, cAdvisor, Loki/Promtail). "
        "He personally detected and mitigated a LIVE cryptojacking attack "
        "on this personal cluster using Prometheus alerts, resolving it "
        "in approximately 5 minutes, and separately recovered "
        "independently from a Traefik ingress outage."
    )),
    ("project-mission-os", (
        "Mission OS (iamheet.in) is Heet's own portfolio — an interactive "
        "DevOps Mission Control platform built with React/TanStack and "
        "Framer Motion, containerized with Docker. It visualizes cloud "
        "infrastructure, deployment workflows, observability, "
        "AI-assisted navigation (Jarvis), and production environments. "
        "Request flow: Users -> React / Vite Client -> Terminal Command "
        "Bus -> Metrics Aggregator -> Local Browser."
    )),
    ("project-cryptonexusai", (
        "CryptoNexusAI (crypto-nexus.in) is an AI-powered cryptocurrency "
        "analytics platform featuring OpenAI integration, built with "
        "Next.js, Dockerized, hosted on AWS EC2 behind an Nginx reverse "
        "proxy. Request flow: Users -> Nginx Gate Proxy -> AWS EC2 Host "
        "-> Docker Container -> OpenAI API."
    )),
    ("project-royalstay", (
        "Royal Stay (royalstay.me) is a hotel booking platform built with "
        "React.js, Node.js, JWT authentication, and MongoDB, deployed on "
        "Microsoft Azure. Request flow: Users -> JWT Auth Gate -> Node "
        "Express API -> MongoDB Atlas -> Azure App Host."
    )),
    ("project-learnwithh", (
        "LearnWithH is a financial blogging platform built with React.js, "
        "Supabase authentication, and a PostgreSQL database."
    )),
    ("contact", (
        "Heet can be contacted by email at iamheetchokshi@gmail.com, by "
        "phone at +91 90996 66950, on LinkedIn at "
        "linkedin.com/in/iamheetchokshi, or on GitHub at github.com/iamheet. "
        "He is open to AWS DevOps and cloud architecture roles."
    )),
]


def main():
    uri = os.getenv("MONGODB_URI")
    if not uri:
        print("[!] MONGODB_URI is not set. Add it to backend/.env first.")
        sys.exit(1)

    gemini_key = os.getenv("GEMINI_API_KEY_1") or os.getenv("GEMINI_API_KEY_2")
    if not gemini_key:
        print("[!] No GEMINI_API_KEY_1/2 set — can't generate embeddings.")
        sys.exit(1)

    client = genai.Client(api_key=gemini_key)
    collection = _knowledge_collection()

    for doc_id, content in CHUNKS:
        vector = embed_text(content, client)
        if vector is None:
            print(f"[!] Skipping '{doc_id}' — embedding failed.")
            continue

        collection.delete_many({"source": "static", "docId": doc_id})
        collection.insert_one({
            "content": content,
            "embedding": vector,
            "source": "static",
            "docId": doc_id,
            "createdAt": datetime.now(timezone.utc),
        })
        print(f"[+] Ingested '{doc_id}' ({len(content)} chars).")

    print(f"[=] Done. {len(CHUNKS)} static chunks processed.")


if __name__ == "__main__":
    main()
