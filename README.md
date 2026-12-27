# 🩺 MediCue AI – AI-Powered Healthcare Platform

**Making Healthcare Smarter, Simpler, and More Accessible with AI.** 💙

## 🌐 Live Website

**Explore MediCue AI:** https://medicue-ai-frontend.vercel.app/

MediCue AI is an AI-assisted healthcare platform designed to connect patients and doctors through intelligent chest X-ray analysis, medical report simplification, and AI-powered healthcare assistance.

The platform combines digital healthcare workflows with AI-assisted medical image analysis to help patients better understand medical information and support healthcare professionals with preliminary insights.

## ✨ Key Features

### 👤 Patient Portal

- 🔐 Patient Registration and Secure Login
- 📤 Upload Chest X-ray Images and Medical Documents
- 📋 View Previously Uploaded Scans and Scan History
- 🔍 Compare Previous and Current Scan Analysis
- 🧠 AI-Assisted Chest X-ray Analysis
- 📊 View Prediction Scores across 18 Chest X-ray Pathology Categories
- 🔥 Grad-CAM Heatmap Visualization of AI Findings
- 📄 Generate and Download Medical Reports in PDF Format
- 📖 Simplify and Understand Complex Medical Reports
- 💬 AI Healthcare Assistant
- 🏥 Explore Doctors and Doctor Profiles
- 📅 Book and Manage Doctor Appointments
- 📎 Attach Relevant X-ray Scans and Consultation Reasons to Appointment Requests
- 🩺 Explore Medical Camps and Health Workshops

### 👨‍⚕️ Doctor Portal

- 🔐 Doctor Registration and Secure Login
- 📊 Interactive Doctor Dashboard
- 📂 View and Review Patient Cases
- 🩻 Upload and Analyze Chest X-ray Images
- 🔬 Review AI-Assisted Preliminary Findings
- 📊 Access 18 Pathology Prediction Scores
- 🔥 View Grad-CAM Heatmap Visualizations
- 📅 Review and Manage Patient Appointments
- ✅ Approve Appointment Requests and Update Appointment Status
- 🖼️ Access Patient-Submitted X-ray Attachments
- 👤 Doctor Profile Management
- 🤖 AI Healthcare Assistant for Doctors

### 🧠 AI-Powered Chest X-ray Analysis

MediCue AI integrates the **TorchXRayVision DenseNet-121** model for AI-assisted chest X-ray analysis.

The model provides prediction scores across 18 pathology categories:

1. Atelectasis
2. Consolidation
3. Infiltration
4. Pneumothorax
5. Edema
6. Emphysema
7. Fibrosis
8. Effusion
9. Pneumonia
10. Pleural Thickening
11. Cardiomegaly
12. Nodule
13. Mass
14. Hernia
15. Lung Lesion
16. Fracture
17. Lung Opacity
18. Enlarged Cardiomediastinum

**Additional AI capabilities:**
- Grad-CAM-based visualization for supported predictions.
- Heatmap overlay visualization to highlight relevant image regions.
- Preliminary AI findings for review by qualified healthcare professionals.

### 📄 Medical Report Processing and AI Assistance

- Upload and process medical documents.
- Extract text from supported PDF documents using OCR and document processing.
- Simplify complex medical terminology.
- Provide AI-assisted healthcare information through a conversational assistant.
- Use retrieval-augmented information retrieval to support healthcare responses.

### 📊 Medical Scan History and Comparison

- Maintain access to previously uploaded scans.
- Review available historical AI analysis.
- Display recorded findings for side-by-side comparison.
- Support understanding of recorded scan information over time.

## 🛠️ Technology Stack

### 🎨 Frontend
- ⚛️ React
- ▲ Next.js (App Router)
- 📘 TypeScript
- 🎨 Tailwind CSS
- 📝 React Hook Form
- ✅ Zod
- 🔄 TanStack Query

### ⚙️ Backend
- 🐍 Python
- 🚀 FastAPI
- 🛡️ Pydantic
- 🔗 SQLAlchemy
- 🔄 Alembic Database Migrations
- 🗄️ PostgreSQL
- ☁️ Supabase
- 🔐 Secure Session Authentication
- 📦 Supabase Private Storage

### 🧠 Artificial Intelligence and Document Processing
- 🩻 TorchXRayVision
- 🧠 DenseNet-121
- 🔥 Grad-CAM
- 💬 Groq API
- 🔎 BM25-based Retrieval-Augmented Generation (RAG)
- 📄 PyMuPDF
- 🔍 Tesseract OCR
- 🖼️ Pillow and NumPy

### ☁️ Deployment and Hosting
- ▲ Vercel – Frontend Deployment
- 🚀 Render – Backend Deployment
- ☁️ Kaggle Notebook API – Hosted X-ray Model Inference
- 🔗 ngrok – Secure API Tunneling

## 🏗️ System Architecture

MediCue AI follows a frontend-backend architecture with a separate AI inference service.

1. **Frontend:** Next.js provides dedicated patient and doctor interfaces.
2. **Backend:** FastAPI manages authentication, patient records, appointments, scan uploads, and application APIs.
3. **Database:** PostgreSQL stores application and healthcare workflow data.
4. **File Storage:** Supabase Private Storage manages uploaded medical scans and documents.
5. **AI Inference:** The hosted TorchXRayVision model processes chest X-ray images and returns prediction scores.
6. **AI Visualization:** Grad-CAM generates visual explanations for supported model predictions.
7. **AI Assistant:** Groq and BM25-based retrieval support healthcare assistance and medical information workflows.

## 🚀 Getting Started

Follow these steps to run the frontend locally.

### 📌 Prerequisites

Make sure you have installed:

- Node.js
- npm
- Git

### 1️⃣ Clone the Repository

```bash
git clone https://github.com/padmapriya0128-collab/Medicue_AI.git
```

### 2️⃣ Navigate to the Project Folder

```bash
cd Medicue_AI
```

### 3️⃣ Install Dependencies

```bash
npm install
```

### 4️⃣ Start the Development Server

```bash
npm run dev
```

### 5️⃣ Open in Browser 🌐

Visit:

http://localhost:3000

**Note:** Running the frontend locally does not automatically start the backend or AI inference service. Their environment configuration and services must also be available for full functionality.

## 📍 Project Status

MediCue AI has progressed from frontend development to an integrated full-stack healthcare application.

- ✅ Patient and doctor portal workflows
- ✅ FastAPI backend integration
- ✅ PostgreSQL database integration
- ✅ Supabase private file storage
- ✅ Secure authentication and session handling
- ✅ AI-assisted chest X-ray analysis with 18 pathology outputs
- ✅ Grad-CAM visualization
- ✅ Medical report generation
- ✅ Patient-doctor appointment workflows
- 🚧 Final production acceptance testing and AI hosting reliability improvements

## 👥 Contributors

- 👩‍💻 **Padmaa Priya** – Frontend Development and Patient/Doctor Interface
- 👩‍💻 **Saniya** – Backend Development, API Integration, Database and Storage Integration, AI Model Integration, and Doctor-side Workflow Development

## ⚠️ Medical Disclaimer

MediCue AI is an academic and demonstration project. Its AI-generated predictions, medical information, and Grad-CAM visualizations are intended for preliminary review and educational purposes only.

AI-generated findings must be independently reviewed by qualified healthcare professionals. This platform does not provide a definitive medical diagnosis and must not replace professional medical advice, diagnosis, or treatment.

## 💙 Our Vision

To make healthcare information more accessible, understandable, and supportive through the power of Artificial Intelligence.

---

🩺 **MediCue AI**

*Smarter Insights. Better Understanding. Healthier Futures.* 💙
