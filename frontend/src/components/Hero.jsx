import React from 'react';
import { ArrowRight, LayoutDashboard, Compass } from 'lucide-react';

export default function Hero({ onExploreDashboard }) {
  return (
    <section className="hero-section">
      <div className="container">
        <div className="hero-content">
          {/* Badge */}
          <div className="hero-badge">
            <Compass size={16} />
            <span>DISASTER RELIEF LOGISTICS &amp; INTELLIGENCE PLATFORM</span>
          </div>

          {/* Main Heading */}
          <h1 className="hero-title">
            Smarter Disaster Relief.{' '}
            <span className="hero-title-accent">Stronger Communities.</span>
          </h1>

          {/* Description */}
          <p className="hero-description">
            Bringing disaster intelligence, community needs, and relief resources
            together, ReliefOpt empowers coordinators to prioritise urgent
            requirements and make smarter, data-driven decisions for efficient and
            equitable distribution of essential supplies.
          </p>

          {/* Call to Actions */}
          <div className="hero-cta-group">
            <button
              onClick={onExploreDashboard}
              className="btn btn-primary"
              aria-label="Explore ReliefOpt Dashboard"
            >
              <LayoutDashboard size={18} />
              <span>Explore Dashboard</span>
              <ArrowRight size={16} />
            </button>

            <a href="#workflow" className="btn btn-secondary">
              <span>View Distribution Pipeline</span>
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
