import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Upload, Mic, Shield, Sparkles } from 'lucide-react';
import { motion } from 'framer-motion';
import axios from 'axios';

const LandingPage: React.FC = () => {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const navigate = useNavigate();

  const handleStartInterview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name) return;

    setIsLoading(true);
    try {
      const formData = new FormData();
      if (file) formData.append('pdf', file);
      formData.append('candidate_name', name);

      const response = await axios.post('http://localhost:8000/api/interview/start', formData);
      const data = response.data;
      
      // Navigate to room with credentials
      navigate('/interview', { state: { ...data } });
    } catch (error) {
      console.error("Failed to start", error);
      alert("Error starting interview. Is the backend running?");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg-dark flex flex-col items-center justify-center p-6 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-brand-blue/10 via-bg-dark to-bg-dark">
      <div className="max-w-4xl w-full">
        {/* Header */}
        <motion.div 
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center mb-16"
        >
          <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-brand-blue/10 border border-brand-blue/20 text-brand-cyan text-xs font-semibold uppercase tracking-wider mb-6">
            <Sparkles size={14} />
            <span>Next-Gen Talent Acquisition</span>
          </div>
          <h1 className="text-6xl font-bold mb-6 tracking-tight">
            jobGenesis <span className="bg-clip-text text-transparent bg-gradient-to-r from-brand-cyan to-brand-blue">Interviewer</span>
          </h1>
          <p className="text-white/60 text-xl max-w-2xl mx-auto leading-relaxed">
            Experience the future of hiring with our real-time, multimodal AI agent. 
            Upload your resume and start a voice-first technical interview.
          </p>
        </motion.div>

        {/* Feature Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-16">
          {[
            { icon: <Mic className="text-brand-cyan" />, title: "Voice First", desc: "Sub-500ms latency voice interaction." },
            { icon: <Shield className="text-brand-blue" />, title: "Anti-Cheat", desc: "Gaze tracking for session integrity." },
            { icon: <Upload className="text-brand-cyan" />, title: "Adaptive", desc: "Questions based on your resume context." }
          ].map((feature, i) => (
            <motion.div 
              key={i}
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: 0.1 * i }}
              className="glass-panel p-6 rounded-2xl flex flex-col items-center text-center group hover:border-brand-blue/30 transition-colors"
            >
              <div className="p-3 rounded-xl bg-white/5 mb-4 group-hover:scale-110 transition-transform">
                {feature.icon}
              </div>
              <h3 className="font-semibold text-lg mb-2">{feature.title}</h3>
              <p className="text-white/40 text-sm leading-relaxed">{feature.desc}</p>
            </motion.div>
          ))}
        </div>

        {/* Start Card */}
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4 }}
          className="glass-panel p-8 rounded-3xl relative overflow-hidden group"
        >
          <div className="absolute top-0 right-0 p-8 transform translate-x-1/4 -translate-y-1/4 opacity-10 group-hover:opacity-20 transition-opacity">
            <Upload size={200} className="text-brand-blue" />
          </div>

          <form onSubmit={handleStartInterview} className="relative z-10 space-y-6 max-w-lg">
            <div className="space-y-2">
              <label className="text-sm font-medium text-white/60 block">Full Name</label>
              <input 
                type="text" 
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Enter your name"
                className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 outline-none focus:border-brand-blue focus:ring-1 focus:ring-brand-blue transition-all"
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-white/60 block">Upload Resume (PDF)</label>
              <div className="relative group/upload cursor-pointer">
                <input 
                  type="file" 
                  accept=".pdf"
                  onChange={(e) => setFile(e.target.files ? e.target.files[0] : null)}
                  className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-20"
                />
                <div className="w-full border-2 border-dashed border-white/10 group-hover/upload:border-brand-blue/30 rounded-xl p-8 flex flex-col items-center justify-center transition-colors">
                  <div className="p-3 bg-white/5 rounded-full mb-3 text-white/40">
                    <Upload size={24} />
                  </div>
                  <span className="text-sm text-white/40 group-hover/upload:text-white/60">
                    {file ? file.name : "Drag and drop or click to upload"}
                  </span>
                </div>
              </div>
            </div>

            <button 
              disabled={isLoading}
              className={`w-full py-4 rounded-xl font-bold text-lg transition-all flex items-center justify-center space-x-2 
                ${isLoading ? 'bg-white/10 cursor-not-allowed' : 'bg-gradient-to-r from-brand-cyan to-brand-blue hover:scale-[1.02] hover:shadow-[0_0_20px_rgba(59,130,246,0.3)] active:scale-[0.98]'}`}
            >
              {isLoading ? (
                <div className="w-6 h-6 border-2 border-white/20 border-t-white rounded-full animate-spin" />
              ) : (
                <>
                  <span>Begin AI Interview</span>
                  <Mic size={20} />
                </>
              )}
            </button>
          </form>
        </motion.div>
      </div>
    </div>
  );
};

export default LandingPage;
