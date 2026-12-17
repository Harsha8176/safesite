SafeSite AI — Intelligent PPE Compliance Detection
AI-powered workplace safety monitoring using computer vision.

SafeSite AI is a computer vision project designed to identify safety helmets and high-visibility safety vests in construction sites and industrial workplaces. It aims to assist safety teams in reviewing personal protective equipment (PPE) compliance from recorded video footage.
Problem Statement
Manual monitoring of safety equipment across busy worksites can be time-consuming and inconsistent. Workers may enter hazardous areas without the required equipment, increasing exposure to workplace risks. SafeSite AI applies object detection to video footage to support faster, more consistent safety reviews.
Key Features
- Detects safety helmets and high-visibility safety vests using a custom-trained YOLO model.
- Processes recorded construction and industrial workplace footage.
- Visualizes PPE detections using bounding boxes, class labels and confidence scores.
- Supports a workflow for identifying possible missing-equipment cases through person-level PPE association.
- Provides a foundation for automated workplace compliance analytics and incident monitoring.
System Architecture
```mermaid
flowchart TD
    A[Workplace video] --> B[OpenCV frame extraction]
    B --> C[YOLO PPE detection]
    C --> D[Helmet and vest detections]
    D --> E[Annotated video]
    D --> F[Person-level compliance assessment]
    F --> G[Safety review]
```
The compliance-assessment branch describes the intended system workflow. Individual video detections must be associated with the correct worker before a missing-equipment alert can be considered reliable.
Technology Stack
Technology	Purpose
Python	Core application and video processing
Ultralytics YOLO11	PPE object detection
PyTorch	Model training and inference
OpenCV	Video processing and visualization
FastAPI	Backend API
React + Vite	Frontend dashboard
Kaggle	GPU-based model training
Model and Dataset
The PPE model was developed using transfer learning with YOLO11 and labeled workplace-safety images.

The two target object classes are:
Class	Description
safety_helmet	Protective safety helmet
safety_vest	High-visibility safety vest
Model performance should be evaluated using precision, recall, mAP@50, mAP@50–95 and representative footage from the intended workplace. Final metrics are not reported here until verified for the exact released checkpoint.
Getting Started
1. Clone the repository
git clone https://github.com/Harsha8176/SafeSite.git
cd SafeSite
2. Install Python dependencies
From the project directory, install the listed requirements:
pip install -r requirements.txt
If a requirements file is not included in this version, install the core inference and API packages:
pip install ultralytics opencv-python fastapi uvicorn python-multipart
3. Configure model weights
Place the custom PPE checkpoint in the model location specified by your backend configuration. Trained weights are not included in this repository unless explicitly distributed separately.
4. Run the backend
If the backend entry point is backend.py, run:
python backend.py
5. Run the frontend
If the React application is located in frontend/, open a second terminal and run:
cd frontend
npm install
npm run dev
Open the local URL printed by Vite.

The exact model filename, entry point and folder names may vary with the project version.
Example Workflow
1. Upload an authorized workplace video.
2. Read video frames using OpenCV.
3. Run the trained PPE detector.
4. Overlay detected helmets and vests on the footage.
5. Review flagged or uncertain observations before taking any action.
Practical Applications
- Construction site safety monitoring
- Industrial and manufacturing facilities
- Warehouse and logistics safety reviews
- PPE compliance audits
- Workplace safety training and demonstrations
Limitations
- Small or occluded equipment, poor lighting and low-resolution footage can reduce detection accuracy.
- A missed PPE detection does not necessarily mean a worker is not wearing equipment.
- This model detects helmet and vest objects; other equipment requires additional training or separate models.
- Processing throughput depends on video resolution, inference settings and available CPU/GPU resources.
- SafeSite AI is an assistive monitoring tool, not a replacement for a qualified safety professional or an independently validated safety system.
Use only authorized footage and follow applicable workplace privacy policies.
Future Improvements
- Person-specific PPE association and persistent worker tracking.
- Configurable safety zones and sustained violation alerts.
- CPU inference optimization with ONNX or OpenVINO.
- Multi-camera and RTSP stream support.
- Exportable compliance reports and incident analytics.
Author
Harsha Patel — Computer Vision Engineer
