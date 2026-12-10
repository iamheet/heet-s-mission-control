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
        "Heet Chokshi is a Software & DevOps Engineer based in Ahmedabad, "
        "Gujarat, India, with professional experience at Softedge Infotech. "
        "He holds a Master of Computer Applications (MCA) and is currently "
        "available for new Software Engineer and DevOps opportunities."
    )),
    ("skills", (
        "Heet's technical skills: Cloud — AWS (EC2, VPC, S3, IAM, Route53), "
        "Azure. DevOps — Docker, Kubernetes, GitHub Actions, Nginx, Linux "
        "Administration. Monitoring — Prometheus, Grafana. Backend — "
        "Node.js, Python, FastAPI. Frontend — React, Next.js, TanStack. "
        "Databases — MongoDB, PostgreSQL, MySQL, Supabase, Redis. "
        "AI/ML — OpenAI APIs, LLM integration."
    )),
    ("project-mission-os", (
        "Mission OS (iamheet.in) is Heet's own portfolio — an interactive "
        "DevOps Mission Control platform built with React/TanStack and "
        "Framer Motion, containerized with Docker, and deployed on AWS "
        "EC2. It visualizes cloud infrastructure, deployment workflows, "
        "observability, AI-assisted navigation (Jarvis), and production "
        "environments. Request flow: Users -> React / Vite Client -> "
        "Terminal Command Bus -> Metrics Aggregator -> Local Browser."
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
    ("experience", (
        "At Softedge Infotech, Heet worked as a Software & DevOps Engineer: "
        "writing APIs, migrating legacy systems to Docker containers, "
        "configuring secure AWS environments, building GitHub Actions "
        "CI/CD pipelines, and setting up Prometheus/Grafana metrics and "
        "alerting."
    )),
    ("contact", (
        "Heet can be contacted by email at iamheetchokshi@gmail.com, on "
        "LinkedIn at linkedin.com/in/iamheetchokshi, or on GitHub at "
        "github.com/iamheet. He is open to Software Engineer and DevOps "
        "roles."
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
