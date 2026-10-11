<div align="center">

# 🛰️ TRINETRA: AI Disaster Intelligence & Early Warning System

[![Live Demo](https://img.shields.io/badge/Live%20Platform-aipredictiondisastersystem.vercel.app-0070F3?style=for-the-badge&logo=vercel&logoColor=white)](https://aipredictiondisastersystem.vercel.app)

[![React](https://img.shields.io/badge/Frontend-React%2018%20%7C%20Vite-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/Language-TypeScript-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://python.org/)
[![Scikit-Learn](https://img.shields.io/badge/ML-Scikit--Learn-F7931E?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![Vercel](https://img.shields.io/badge/Deploy-Vercel%20Serverless-000000?logo=vercel&logoColor=white)](https://vercel.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**TRINETRA** (*The All-Seeing Eye*) is a real-time natural hazard intelligence platform designed to protect lives and coordinate humanitarian emergency relief across India. Powered by dual ensemble machine learning models trained on verified historical observations and live atmospheric/seismic telemetry.

### 🌐 **[Launch Live Platform ➔ https://aipredictiondisastersystem.vercel.app](https://aipredictiondisastersystem.vercel.app)**

[Live Demo](https://aipredictiondisastersystem.vercel.app) • [Architecture](#-system-architecture) • [ML Specifications](#-machine-learning--empirical-validation) • [Quickstart](#-local-installation--setup) • [API Docs](#-api-endpoints)

---

</div>

## 📌 Executive Summary

Disaster response often suffers from the critical latency gap between raw meteorological telemetry and actionable emergency directives. TRINETRA eliminates this gap by:
1. Ingesting live surface atmospheric observations (precipitation, wind velocity, temperature, barometric pressure, relative humidity) and real-time seismic tremors.
2. Running low-latency ML inference across dual calibrated ensembles (evaluated under both random hold-out and leakage-aware event-wise validation).
3. Mapping threat probabilities directly to **NDMA (National Disaster Management Authority) safety directives**, relief logistics (shelters, NDRF teams, medical triage), and **official 24/7 emergency helplines**.
4. Providing a watermark-free **Tactical Geospatial Threat Map** covering every city, district, and town across India.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Data_Ingestion["1. Live Telemetry Ingestion"]
        A1[Open-Meteo & OpenWeather APIs] -->|Atmospheric Sensors| B
        A2[USGS ANSS Seismic Feed] -->|Richter Magnitude| B
        A3[ECMWF Copernicus ERA5] -->|Historical Baselines| B
        B[Vectorized Ingestion Engine]
    end

    subgraph ML_Ensemble["2. Dual Machine Learning Pipeline"]
        B --> C1[Random Forest Binary Risk Classifier\nAccuracy: 98.17%]
        B --> C2[Gradient Boosting Multi-Class Classifier\nAccuracy: 97.15%]
        C1 --> D[Calibrated Threat Probability Engine]
        C2 --> D
    end

    subgraph Intelligence["3. Disaster Intelligence Engine"]
        D --> E1[5-Point Sensor Telemetry Grid]
        D --> E2[Specific Hazard Vector Probability]
        D --> E3[Disaster Protocols & Directives]
        D --> E4[Relief Logistics & NDRF Plan]
        D --> E5[24/7 Verified Emergency Helplines]
    end

    subgraph Presentation["4. Client Presentation Layer"]
        E1 & E2 & E3 & E4 & E5 --> F1[Threat Intelligence Map\nLeaflet Esri Canvas]
        E1 & E2 & E3 & E4 & E5 --> F2[Predict AI Simulator\nInteractive Telemetry]
        E1 & E2 & E3 & E4 & E5 --> F3[Emergency Dashboard\nEmpirical Trends]
    end
```

---

## 🌪️ Monitored Hazard Vectors & Geographic Mapping

| Hazard Vector | Primary Physical Precursors | Pan-India High-Vulnerability Zones |
|---|---|---|
| 🌊 **Flood** | Rainfall intensity, drainage saturation, relative humidity $>75\%$ | Ganga-Brahmaputra basin (Prayagraj, Patna, Guwahati, Mumbai, Chennai, Kochi) |
| 🌀 **Cyclone** | Barometric pressure drop $<1000$ hPa, sustained winds $>28$ km/h | Bay of Bengal & Arabian Sea (Kolkata, Bhubaneswar, Puri, Visakhapatnam) |
| ⛰️ **Landslide** | Torrential rainfall on steep gradients, soil overburden | Western Ghats & Himalayas (Wayanad, Shimla, Dehradun, Srinagar, Chamoli) |
| 🏚️ **Earthquake** | Micro-seismic fault slip, tectonic strain | Seismic Zones IV & V (Bhuj, Kutch, Himalayan foothills, Delhi-NCR) |
| ☀️ **Drought** | Precipitation deficit, ambient temperatures $>36^\circ\text{C}$, humidity $<40\%$ | Arid & semi-arid zones (Jaipur, Jodhpur, Marathwada, Rayalaseema) |

---

## 🔬 Machine Learning Evaluation & Dataset Caveats

### Evaluation (what the numbers mean)

| Protocol | Binary RF acc. | Six-class GB acc. |
|---|---|---|
| Random 80:20 hold-out (original baseline) | 98.17% | 97.15% |
| Event-wise 5-fold CV (whole windows held out) | 91.3% | 81.5% |
| City-blocked 5-fold CV | 83.3% | 67.7% |
| Weather-only 5-class (no Earthquake class), event-wise / city-blocked | — | 80.8% / 59.2% |

> **Note on Protocol:** The random 80:20 hold-out split is optimistic because successive hourly measurements from the same multi-day physical disaster event appear in both training and test partitions. For realistic generalization performance, refer to the **event-wise** or **city-blocked** cross-validation metrics. The evaluation corpus comprises 94 windows (46 hazard events, 48 normal city-season baselines); confidence intervals are approximately ±4 points (binary) and ±7 points (six-class). All experiments can be reproduced using `scripts/` (see [`scripts/RUN_ORDER.md`](scripts/RUN_ORDER.md)).

### Dataset Caveats & Implementation Notes
* **Earthquake rows are templated, not observed:** All 19 earthquake events share a 15-hour weather sequence template (rainfall 0; humidity 40, 43, 46, ...; temperature 20, 22, 24, ...; pressure 995, 997, ...; wind 4, 5, 6, ...); only the seismic magnitude differs. 
* **Normal windows are mild-season city samples:** 12 cities × mild summer / post-monsoon autumn / pre-monsoon spring / winter (144 h each); none is a monsoon window, so seasonality is confounded with the label.
* **Window labels:** Every hour of an active disaster window is labelled hazard, including lead-in and recession tails.
* **Drought dynamics:** Drought is a slow hydrological process and is imperfectly captured by isolated 72–216 h observation windows.
* **Deployed service heuristic:** In the live application backend, when a raw model threat score falls below 15, the service substitutes a city/state keyword baseline for the hazard type and an advisory threat percentage.
* **Inference latency:** Standalone CPU model inference is approximately 15–17 ms per transaction. Real-world end-to-end latency across the deployed Vercel API can be measured using `scripts/measure_latency.py`.

## Data and licensing
`ml/verified_disaster_dataset.csv` holds 10,362 hourly records in 94 event or city-season windows.
- Atmospheric variables for the 27 ERA5-based event windows and the 48 normal windows come from
  ERA5 reanalysis (CC BY 4.0; attribute the Copernicus Climate Change Service).
- The 330 earthquake rows (19 USGS events) carry USGS magnitudes (public domain), but their
  atmospheric values are a fixed template (rainfall 0; humidity 40, 43, 46, ...; temperature
  20, 22, 24, ...; pressure 995, 997, ...; wind 4, 5, 6, ...) and are NOT ERA5 observations.
- Event selection, dates and hazard classes come from EM-DAT (CRED/UCLouvain). EM-DAT is free
  for research under its terms of use, requires citation, and forbids creating derivative
  databases of EM-DAT or passing EM-DAT content to unauthorised users. Users who need EM-DAT records must obtain them from
  https://www.emdat.be.

---

## 🛠️ Technology Stack

| Layer | Technologies | Role in System |
|---|---|---|
| **Frontend** | React 18, Vite 6, TypeScript | Client Single Page Application (SPA) |
| **Styling** | Tailwind CSS v4, Lucide Icons | Dark HUD tactical styling, glassmorphism |
| **Animation** | Motion (Framer Motion) | Fluid telemetry and layout transitions |
| **Mapping** | Leaflet.js, Esri Canvas | Watermark-free geospatial hazard mapping |
| **Charts** | Recharts | 7-day empirical database observation trends |
| **Backend** | FastAPI, Uvicorn, Python 3.11 | High-throughput asynchronous REST API |
| **ML Engine** | Scikit-learn, Joblib, NumPy, Pandas | Dual trained ensemble model inference |
| **Storage** | SQLite, SQLAlchemy ORM | Dual-mode observation logging (stateless serverless / local) |
| **Deployment** | 100% Native Vercel Serverless | Global Edge CDN (Frontend) + Python ASGI Functions (Backend) |

---

## 📁 Repository Structure

```
Trinetra-AI-Powered-Disaster-Prediction-System/
├── 📄 .gitignore                  # Pinned exclusion rules (venv, datasets, cache)
├── 📄 ATTRIBUTIONS.md             # Data citations (ECMWF Copernicus, CRED EM-DAT, USGS)
├── 📄 LICENSE                     # MIT Open-Source License
├── 📄 README.md                   # System documentation & deployment guide
├── 📄 package.json                # Monorepo build & development scripts
├── 📄 requirements.txt            # Python serverless dependencies
├── 📄 vercel.json                 # Vercel routing rules & rewrites
├── 📁 api/                        # Vercel Serverless Function Bridge
│   ├── index.py                   # FastAPI ASGI adapter & path normalizer
│   ├── [...slug].py               # Dynamic catch-all API router
│   └── requirements.txt           # Pinned runtime dependencies
├── 📁 backend/                    # Core Python FastAPI Application
│   ├── database.py                # Dual SQLite engine (temp serverless / persistent local)
│   ├── main.py                    # 14 REST API endpoints & scheduler guard
│   ├── models.py                  # SQLAlchemy ORM schemas
│   ├── requirements.txt           # Local development dependencies
│   ├── model.pkl                  # Trained binary risk classifier (9.40 MB)
│   ├── disaster_type_model.pkl    # Trained multi-hazard classifier (26.71 MB)
│   └── services/                  # Real-time weather, seismic, risk & relief logic
├── 📁 frontend/                   # React 18 + Vite 6 Single Page Application
│   ├── index.html                 # App entrypoint
│   ├── package.json               # Frontend dependencies (Leaflet, Tailwind, Recharts)
│   ├── vite.config.ts             # Vite build configuration
│   └── src/                       # Interactive UI, tactical maps, and live simulator
├── 📁 ml/                         # Machine Learning Pipeline
│   ├── train_model.py             # Reproducible dual-ensemble training script
│   └── verified_disaster_dataset.csv # Clean verified training dataset
├── 📁 scripts/                    # Reproduction & evaluation suite (CV protocols, benchmarks, latency)
│   ├── evaluate_trinetra.py       # Main evaluation script
│   ├── RUN_ORDER.md               # Step-by-step reproduction guide
│   └── measure_latency.py         # End-to-end deployed API latency benchmark
└── 📁 public/                     # Pre-compiled static assets for Edge CDN
    ├── index.html
    └── assets/
```

---

## 🚀 Local Installation & Setup

### Prerequisites
- **Node.js**: v18.0 or higher
- **Python**: v3.11 or higher
- **Git**: Installed and configured

### 1. Clone the Repository
```bash
git clone https://github.com/Tahaniazi786/Trinetra-AI-Powered-Disaster-Prediction-System.git
cd Trinetra-AI-Powered-Disaster-Prediction-System
```

### 2. Backend Setup
```bash
cd backend

# Create and activate a virtual environment
python -m venv venv

# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS/Linux:
# source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the FastAPI server
python -m uvicorn main:app --reload --port 8000
```
Backend API will be live at: `http://127.0.0.1:8000` (Swagger docs: `http://127.0.0.1:8000/docs`).

### 3. Frontend Setup
In a new terminal:
```bash
cd frontend

# Install Node dependencies
npm install

# Start the Vite development server
npm run dev
```
Frontend App will be live at: `http://localhost:5173`.

---

## 🌐 Full-Stack Vercel Deployment

TRINETRA is architected as a **unified monorepo** where both the React Vite frontend and the Python FastAPI ML backend deploy natively onto **Vercel** with zero third-party backend servers required.

### 🚀 One-Click Deploy on Vercel
1. Go to your **[Vercel Dashboard](https://vercel.com/new)**.
2. Select and **Import** your `Trinetra-AI-Powered-Disaster-Prediction-System` repository.
3. Keep all default project settings untouched (**no environment variables needed**).
4. Click **Deploy**.
5. Both the Python serverless functions and the React frontend will deploy automatically on your live URL!

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | API liveness probe & ML model status |
| `GET` | `/weather/live?city={city}` | Real-world telemetry + instant ML inference for ANY Indian city |
| `POST` | `/predict` | Multi-parametric risk evaluation on custom measurements |
| `GET` | `/locations` | Live hazard assessment for 15 primary national monitored nodes |
| `GET` | `/locations/lookup?query={place}` | Pan-India dynamic geocoding, ML scoring & node pinning |
| `GET` | `/dashboard/stats` | Aggregated national risk statistics & hazard distributions |
| `GET` | `/dashboard/charts` | 7-day empirical telemetry trends from database logs |
| `GET` | `/history` | Verified CRED EM-DAT historical Indian disasters with citations |

---

## 📞 24/7 Verified Indian Emergency Contacts

Integrated into all client views:
- **National Disaster Helpline:** `1078`
- **State Emergency Operations Centre:** `1070`
- **NDRF Headquarters Control Room:** `011-24363260`
- **National Integrated Emergency:** `112`
- **Ambulance Services:** `108`

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

<div align="center">
<b>TRINETRA DISASTER INTELLIGENCE SYSTEM</b><br>
<i>Engineered for Humanitarian Safety & Accelerated Early Response</i>
</div>
