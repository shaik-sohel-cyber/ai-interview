import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import LandingPage from './components/LandingPage';
import InterviewRoom from './components/InterviewRoom';
import '@livekit/components-styles';

const App: React.FC = () => {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/interview" element={<InterviewRoom />} />
      </Routes>
    </Router>
  );
};

export default App;
