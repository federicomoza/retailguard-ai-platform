# 🛡️ RetailGuard AI — Enterprise E-Commerce & Fintech Intelligence Platform

> **ES:** Plataforma integral (Capstone) de **Ingeniería de Datos + Cloud AWS + IA Aplicada + Power BI + Backend FastAPI** diseñada para el ecosistema E-Commerce & Fintech en Colombia. Implementa arquitectura **Medallion (Bronze → Silver → Gold Star Schema)**, puerta automática de **Data Quality**, motor explicable de **Scoring Antifraude** y **Churn RFM**, **AI BI Copilot**, infraestructura **AWS Terraform + Lambda SQS**, catálogo **DAX experto**, **Docker Compose**, **CI/CD** y una **Torre de Control interactiva en vivo**.  
> **EN:** End-to-end flagship **Data Engineering + AWS Cloud + Applied AI + Power BI + FastAPI** enterprise platform for Colombian E-Commerce & Fintech. Features **Medallion Architecture (Bronze → Silver → Gold Star Schema)**, automated **Data Quality Gate**, **Explainable AI Fraud & RFM Churn Scoring**, **SQL-grounded BI Copilot**, **AWS Terraform + Lambda SQS**, **Expert Power BI DAX**, **Docker Compose**, **GitHub Actions CI**, and a **Live 5-Tab Control Tower**.

🚀 **Live Interactive Control Tower / Probar Plataforma en vivo:** **https://federicomoza.github.io/retailguard-ai-platform/**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-Terraform%20%2B%20Lambda%20%2B%20SQS-FF9900?style=for-the-badge&logo=amazonwebservices&logoColor=white)
![Power BI](https://img.shields.io/badge/Power_BI-DAX%20%2B%20M-F2C811?style=for-the-badge&logo=powerbi&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)

---

## 🏗️ Arquitectura del Sistema / System Architecture

```mermaid
flowchart LR
    SRC["Transactions Stream / Seed"] --> SQS["Amazon SQS + DLQ"]
    SQS --> LMB["AWS Lambda Fraud Scorer\n(infra/lambda_ingest.py)"]
    SRC --> BRONZE["Bronze Layer\n(Raw Immutable)"]
    BRONZE --> DQ{"Data Quality Gate\n(data_pipeline/quality.py)"}
    DQ -->|Failed Rules| QUAR["Quarantine Table"]
    DQ -->|Valid| SILVER["Silver Layer\n(Typed & Enriched)"]
    SILVER --> GOLD["Gold Star Schema\n(fact_transactions · dims · RFM · alerts)"]
    GOLD --> API["FastAPI Backend + AI Copilot\n(backend/api.py)"]
    GOLD --> PBI["Power BI Desktop\n(DAX + Power Query M)"]
    GOLD --> WEB["Live Control Tower\n(GitHub Pages /docs)"]
```

---

## ✨ Componentes Principales / Core Modules

| Módulo / Module | Responsabilidad / Responsibility | Archivo / Path |
| :--- | :--- | :--- |
| **Medallion Pipeline** | Orquestación `Bronze → Silver → Gold` Star Schema + cuarentena DQ | [`data_pipeline/medallion.py`](data_pipeline/medallion.py) |
| **Data Quality Gate** | Validación estricta de esquema, unicidad, rangos y dominio Colombia | [`data_pipeline/quality.py`](data_pipeline/quality.py) |
| **Explainable Fraud AI** | Scoring 0–100 (`ALLOW/REVIEW/BLOCK`) con pesos y razones por señal | [`ai_engine/fraud_scorer.py`](ai_engine/fraud_scorer.py) |
| **RFM Churn Analyzer** | Segmentación `Champions/Loyal/At-Risk/Hibernating` y retención | [`ai_engine/churn_predictor.py`](ai_engine/churn_predictor.py) |
| **AI BI Copilot** | Consultas en lenguaje natural respaldadas por SQL sobre capa Gold | [`ai_engine/copilot.py`](ai_engine/copilot.py) |
| **FastAPI Microservice** | API REST autenticada por `X-API-Key` + Swagger UI `/docs` | [`backend/api.py`](backend/api.py) |
| **AWS Terraform + Lambda** | VPC, S3 Data Lake cifrado (Glacier lifecycle), SQS+DLQ, ECR, IAM | [`infra/main.tf`](infra/main.tf) |
| **Power BI Expert Suite** | Medidas DAX (`YoY %`, `Rolling 7D`, `ABC Pareto`, `RLS`) y Power Query M | [`powerbi/retailguard_measures.dax`](powerbi/retailguard_measures.dax) |
| **Live Control Tower** | App web interactiva de 5 pestañas desplegada en GitHub Pages | [`docs/index.html`](docs/index.html) |

---

## 🚀 Inicio Rápido / Quickstart

### 1. Ejecutar pruebas unitarias e integración / Run test suite
```bash
python -m unittest discover -s tests -v
```

### 2. Correr el pipeline Medallion (Bronze → Silver → Gold)
```bash
python -m data_pipeline.medallion --db data_store/retailguard.db --rows 200
```

### 3. Levantar la API FastAPI (local o Docker Compose)
```bash
# Local
pip install -r requirements.txt
uvicorn backend.api:app --reload
# Swagger UI: http://127.0.0.1:8000/docs

# Docker Compose (ETL + API)
docker compose up --build
```

---

## 👤 Autor / Author

**Federico Moza (Federico Molano)** — Junior Developer · Cloud Engineer (AWS) · AI Engineer · Data & Power BI Engineer  
🎓 Egresado — Universidad Sergio Arboleda · 💼 [LinkedIn](https://www.linkedin.com/in/federico-molano/) · 🌐 [federicomoza.github.io](https://federicomoza.github.io)
