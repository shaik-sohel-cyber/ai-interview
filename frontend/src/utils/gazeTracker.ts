import { FaceLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";

export class GazeTracker {
  private faceLandmarker: FaceLandmarker | null = null;
  private totalFrames = 0;
  private onScreenFrames = 0;
  private lastGazeState = true; 

  async initialize() {
    const filesetResolver = await FilesetResolver.forVisionTasks(
      "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest/wasm"
    );
    this.faceLandmarker = await FaceLandmarker.createFromOptions(filesetResolver, {
      baseOptions: {
        modelAssetPath: `https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task`,
        delegate: "GPU",
      },
      outputFaceBlendshapes: true,
      runningMode: "VIDEO",
      numFaces: 1,
    });
  }

  async processFrame(videoElement: HTMLVideoElement): Promise<{ isLooking: boolean; confidenceScore: number }> {
    if (!this.faceLandmarker || !videoElement.videoWidth) return { isLooking: true, confidenceScore: 100 };

    const results = this.faceLandmarker.detectForVideo(videoElement, performance.now());
    this.totalFrames++;
    
    if (results.faceLandmarks && results.faceLandmarks.length > 0) {
      const landmarks = results.faceLandmarks[0];
      const nose = landmarks[4];
      const leftEye = landmarks[33];
      const rightEye = landmarks[263];
      
      const eyeCenter = (leftEye.x + rightEye.x) / 2;
      const deviation = Math.abs(nose.x - eyeCenter);
      
      const isLookingAtScreen = deviation < 0.05; 
      
      if (isLookingAtScreen) {
        this.onScreenFrames++;
      }
      
      this.lastGazeState = isLookingAtScreen;
    } else {
      this.lastGazeState = false;
    }

    const confidenceScore = Math.floor((this.onScreenFrames / this.totalFrames) * 100);

    return {
      isLooking: this.lastGazeState,
      confidenceScore: confidenceScore,
    };
  }
}
