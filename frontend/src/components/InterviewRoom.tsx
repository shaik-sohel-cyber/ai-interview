import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { 
  LiveKitRoom, 
  RoomAudioRenderer, 
  VoiceAssistantControlBar, 
  useVoiceAssistant,
  AudioVisualizer,
  BarVisualizer,
  StartAudio
} from '@livekit/components-react';
import { Shield, AlertCircle, CheckCircle2, Home, BarChart3, Clock, Share2 } from 'lucide-react';
import { GazeTracker } from '../utils/gazeTracker';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, ResponsiveContainer } from 'recharts';
import CodeWorkspace from './CodeWorkspace';

const InterviewRoom: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { token, room_name, url } = location.state || {};
  
  const [isLookingAtScreen, setIsLookingAtScreen] = useState(true);
  const [gazeScore, setGazeScore] = useState(100);
  const [report, setReport] = useState<any>(null);
  const [isEnded, setIsEnded] = useState(false);
  const [isPolling, setIsPolling] = useState(false);
  
  const videoRef = useRef<HTMLVideoElement>(null);
  const gazeTracker = useRef<GazeTracker>(new GazeTracker());

  useEffect(() => {
    if (!token) {
      navigate('/');
      return;
    }

    // Initialize Gaze Tracker
    const initGaze = async () => {
      try {
        await gazeTracker.current.initialize();
        startTracking();
      } catch (e) {
        console.error("Gaze init failed", e);
      }
    };
    initGaze();

    return () => {
      // cleanup stops here
    };
  }, [token]);

  const startTracking = () => {
    const streamFunc = async () => {
      if (!videoRef.current) return;
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: true });
        videoRef.current.srcObject = stream;
        
        const track = async () => {
          if (videoRef.current && !isEnded) {
            const result = await gazeTracker.current.processFrame(videoRef.current);
            setIsLookingAtScreen(result.isLooking);
            setGazeScore(result.confidenceScore);
            requestAnimationFrame(track);
          }
        };
        track();
      } catch (e) {
        console.error("Media error", e);
      }
    };
    streamFunc();
  };

  const handleEndInterview = async () => {
    if (isEnded) return;
    setIsEnded(true);
    setIsPolling(true);
    
    // Polling mechanism for server-generated report
    const pollInterval = setInterval(async () => {
      try {
        const resp = await axios.post('http://localhost:8000/api/interview/report', { room_name });
        if (resp.data && !resp.data.error) {
          setReport(resp.data);
          setIsPolling(false);
          clearInterval(pollInterval);
        }
      } catch (e) {
        // Report not ready yet, continue polling
      }
    }, 2000);

    // Timeout after 30 seconds
    setTimeout(() => {
      if (isPolling) {
        clearInterval(pollInterval);
        setIsPolling(false);
        // show error if needed
      }
    }, 30000);
  };

  if (!token) return null;

  return (
    <div className="min-h-screen bg-bg-dark text-white overflow-hidden font-sans">
      <LiveKitRoom
        token={token}
        serverUrl={url}
        connect={!isEnded}
        audio={true}
        video={false}
        onDisconnected={handleEndInterview}
        className="h-full"
      >
        <div className="grid grid-cols-1 lg:grid-cols-12 h-screen relative gap-6">
          <div className="absolute top-4 left-1/2 transform -translate-x-1/2 z-50">
            <StartAudio label="Click to Enable Agent Audio" className="bg-brand-cyan text-black px-6 py-2 rounded-full font-bold shadow-lg shadow-brand-cyan/20 hover:scale-105 transition-transform" />
          </div>

          {/* Interview Stage */}
          <div className="lg:col-span-8 flex flex-col p-8 relative">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8 lg:mb-12">
              <div className="flex items-center space-x-3">
                <div className="w-3 h-3 rounded-full bg-brand-cyan animate-pulse" />
                <h2 className="text-xl font-bold tracking-tight">Interview in Progress</h2>
              </div>
              <div className={`px-4 py-2 rounded-full border transition-all flex items-center space-x-2 ${isLookingAtScreen ? 'border-brand-cyan/20 bg-brand-cyan/10 text-brand-cyan' : 'border-red-500/20 bg-red-500/10 text-red-400'}`}>
                <Shield size={16} />
                <span className="text-sm font-semibold whitespace-nowrap">
                  {isLookingAtScreen ? `Proctoring Active (${gazeScore}%)` : "Violation Detected"}
                </span>
              </div>
            </div>

            <div className="flex-1 flex flex-col items-center justify-center space-y-12">
              <div className="relative">
                <div className="absolute inset-0 bg-brand-blue/20 blur-[100px] rounded-full animate-pulse-soft" />
                <div className="relative w-64 h-64 rounded-full bg-panel-dark border border-white/10 flex items-center justify-center p-4">
                  <AgentAvatar />
                </div>
              </div>
              <div className="w-full max-w-md h-24 flex items-center justify-center">
                <AssistantStatus />
              </div>
            </div>

            <div className="mt-auto flex justify-center pb-8">
              <div className="glass-panel p-4 rounded-full flex items-center space-x-4">
                <VoiceAssistantControlBar controls={{ leave: true }} />
              </div>
            </div>
          </div>
          <div className="lg:col-span-4 flex flex-col gap-6 p-8">
            <div className="flex-1 rounded-3xl border border-white/10 bg-panel-dark/60 overflow-hidden min-h-[420px]">
              <CodeWorkspace />
            </div>

            <div className="rounded-3xl border border-white/10 bg-panel-dark/50 p-6 overflow-y-auto min-h-[320px]">
              <h3 className="text-sm font-semibold text-white/40 uppercase tracking-widest mb-6">Internal Monitor</h3>

              <div className="aspect-video rounded-2xl bg-black/40 border border-white/10 overflow-hidden relative mb-8">
                <video ref={videoRef} autoPlay playsInline muted className="w-full h-full object-cover grayscale opacity-50" />
                <div className="absolute bottom-4 left-4 flex items-center space-x-2 bg-black/60 px-3 py-1 rounded-lg text-[10px] font-mono border border-white/10">
                  <div className={`w-1.5 h-1.5 rounded-full ${isLookingAtScreen ? 'bg-green-500' : 'bg-red-500'}`} />
                  <span>GAZE_VECTOR_ACTIVE</span>
                </div>
              </div>

              <div className="space-y-4">
                <div className="glass-panel p-4 rounded-xl border-l-2 border-brand-blue">
                  <p className="text-xs text-white/40 mb-1">Session ID</p>
                  <code className="text-[10px] text-brand-blue font-mono">{room_name}</code>
                </div>

                <div className="text-sm text-white/40 leading-relaxed italic">
                  Our AI proctor is analyzing your ocular patterns, posture, and technical response accuracy in real-time.
                </div>

                <div className="pt-4">
                  <p className="text-[10px] uppercase font-bold text-white/20 mb-2 tracking-widest">Focus Level</p>
                  <div className="w-full h-1 bg-white/5 rounded-full overflow-hidden">
                    <div className="h-full bg-brand-cyan transition-all duration-500" style={{ width: `${gazeScore}%` }} />
                  </div>
                </div>
              </div>
            </div>

            <div className="flex flex-col mt-2">
              <button 
                onClick={handleEndInterview}
                className="mt-4 w-full py-3 rounded-xl bg-white/5 hover:bg-white/10 text-white/60 text-sm font-medium transition-colors"
              >
                Force End Session
              </button>
            </div>
          </div>
        </div>

        {/* Global Components */}
        <RoomAudioRenderer />
        
        {/* End of Interview Modal */}
        <AnimatePresence>
          {isEnded && (
            <motion.div 
               initial={{ opacity: 0 }}
               animate={{ opacity: 1 }}
               className="fixed inset-0 z-50 bg-[#0a0a0b]/95 flex items-center justify-center p-6 backdrop-blur-sm"
            >
              <div className="max-w-2xl w-full">
                {!report ? (
                  <div className="flex flex-col items-center space-y-6 text-center">
                    <div className="w-16 h-16 border-4 border-brand-cyan/20 border-t-brand-cyan rounded-full animate-spin" />
                    <h2 className="text-2xl font-bold">Generating Shadow Report...</h2>
                    <p className="text-white/40">Our LLM is analyzing your transcript and gaze logs.</p>
                  </div>
                ) : (
                  <motion.div 
                    initial={{ scale: 0.9, y: 20 }}
                    animate={{ scale: 1, y: 0 }}
                    className="glass-panel rounded-3xl p-10 relative overflow-hidden"
                  >
                    <div className="bg-gradient-to-br from-brand-cyan/10 to-transparent absolute inset-0 -z-10" />
                    
                    <div className="flex items-center space-x-3 text-brand-cyan mb-8">
                      <BarChart3 size={24} />
                      <h2 className="text-3xl font-bold tracking-tight">The Shadow Report</h2>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-8 mb-10">
                      <div className="space-y-6">
                        <div className="grid grid-cols-2 gap-4">
                          <div className="space-y-1">
                            <span className="text-xs text-white/40 uppercase tracking-widest font-bold flex items-center space-x-2">
                              <Shield size={12} /> <span>Gaze Score</span>
                            </span>
                            <p className={`text-2xl font-bold ${report.gaze_confidence_score > 80 ? 'text-green-400' : 'text-yellow-400'}`}>
                              {report.gaze_confidence_score || gazeScore}%
                            </p>
                          </div>
                          <div className="space-y-1 text-right">
                            <span className="text-xs text-white/40 uppercase tracking-widest font-bold flex items-center justify-end space-x-2">
                              <Clock size={12} /> <span>Score</span>
                            </span>
                            <p className="text-3xl font-black text-brand-blue">
                              {report.overall_score}<span className="text-sm text-white/20">/100</span>
                            </p>
                          </div>
                        </div>

                        <div className="h-64 glass-panel rounded-2xl p-4">
                          <ResponsiveContainer width="100%" height="100%">
                            <RadarChart cx="50%" cy="50%" outerRadius="80%" data={report.heatmap_data}>
                              <PolarGrid stroke="#ffffff10" />
                              <PolarAngleAxis dataKey="subject" tick={{ fill: '#ffffff40', fontSize: 10 }} />
                              <Radar
                                name="Skills"
                                dataKey="value"
                                stroke="#3b82f6"
                                fill="#3b82f6"
                                fillOpacity={0.5}
                              />
                            </RadarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>

                      <div className="space-y-6">
                        <div>
                          <h4 className="text-sm font-bold flex items-center space-x-2 text-green-400 mb-3">
                            <CheckCircle2 size={16} /> <span>Key Strengths</span>
                          </h4>
                          <div className="flex flex-wrap gap-2">
                            {report.strengths.map((s: string, i: number) => (
                              <span key={i} className="px-3 py-1 rounded-lg bg-green-500/10 border border-green-500/20 text-xs text-green-300">
                                {s}
                              </span>
                            ))}
                          </div>
                        </div>

                        <div>
                          <h4 className="text-sm font-bold flex items-center space-x-2 text-red-400 mb-3">
                            <AlertCircle size={16} /> <span>Technical Gaps</span>
                          </h4>
                          <div className="flex flex-wrap gap-2">
                            {report.technical_gaps.map((g: string, i: number) => (
                              <span key={i} className="px-3 py-1 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300">
                                {g}
                              </span>
                            ))}
                          </div>
                        </div>

                        <div className="p-4 rounded-xl bg-white/5 border border-white/10 italic text-white/60 text-[13px] leading-relaxed">
                          "{report.summary}"
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-col sm:flex-row gap-4 mt-6">
                      <button 
                        onClick={() => navigate('/')}
                        className="flex-1 py-4 rounded-xl bg-white/5 hover:bg-white/10 text-white font-bold flex items-center justify-center space-x-2 transition-all"
                      >
                        <Home size={18} />
                        <span>Done</span>
                      </button>
                      <button 
                        onClick={() => {
                          const text = `I just finished my JobGenesis AI Interview! My score: ${report.overall_score}/100. Check out jobGenesis!`;
                          navigator.clipboard.writeText(text);
                          alert("Link & Score copied to clipboard! Ready to share on LinkedIn.");
                        }}
                        className="flex-[2] py-4 rounded-xl bg-gradient-to-r from-brand-cyan to-brand-blue font-bold flex items-center justify-center space-x-2 hover:scale-[1.02] transition-transform"
                      >
                        <Share2 size={18} />
                        <span>Share on LinkedIn</span>
                      </button>
                    </div>
                  </motion.div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </LiveKitRoom>
    </div>
  );
};

const AssistantStatus: React.FC = () => {
  const { state, audioTrack } = useVoiceAssistant();
  
  return (
    <div className="flex flex-col items-center space-y-4">
      <div className="h-12 flex items-center px-6 rounded-full bg-white/5 border border-white/10 min-w-[200px] justify-center">
         {state === 'speaking' && (
           <div className="flex items-center space-x-3">
             <BarVisualizer className="w-24 h-6 text-brand-cyan" trackRef={audioTrack} />
             <span className="text-xs uppercase font-mono text-brand-cyan tracking-tighter">AGENT_SPEAKING</span>
           </div>
         )}
         {state === 'listening' && (
           <span className="text-xs uppercase font-mono text-white/40 tracking-widest animate-pulse">Waiting for response...</span>
         )}
         {state === 'idle' && (
           <span className="text-xs uppercase font-mono text-white/20 tracking-widest">System Calibrating</span>
         )}
      </div>
    </div>
  )
}

const AgentAvatar: React.FC = () => {
  const { audioTrack } = useVoiceAssistant();
  
  if (!audioTrack) {
    return <div className="w-48 h-48 rounded-full bg-brand-cyan/10 animate-pulse border border-brand-cyan/30" />;
  }
  
  return <AudioVisualizer className="w-full h-full text-brand-cyan" trackRef={audioTrack as any} />;
};

export default InterviewRoom;
