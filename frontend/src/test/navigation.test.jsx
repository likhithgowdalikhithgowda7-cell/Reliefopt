import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import Header from '../components/Header';
import LandingPage from '../pages/LandingPage';

describe('Navigation Components', () => {
  describe('Header Component', () => {
    const mockOnSelectTab = vi.fn();

    it('renders the ReliefOpt brand logo and title', () => {
      render(
        <Header status="connected" currentTab="dashboard" onSelectTab={mockOnSelectTab} />
      );

      expect(screen.getByText('ReliefOpt')).toBeInTheDocument();
      expect(screen.getByText('Smart Emergency Relief Distribution')).toBeInTheDocument();
    });

    it('renders the 6 top-level desktop navigation items and notification bell', () => {
      render(
        <Header status="connected" currentTab="dashboard" onSelectTab={mockOnSelectTab} unreadAlertsCount={2} />
      );

      const expectedTopLevel = [
        'Home',
        'Dashboard',
        'Data Management',
        'Disaster Response',
        'Optimization',
        'Analytics & Maps',
      ];

      expectedTopLevel.forEach((label) => {
        expect(screen.getAllByText(label)[0]).toBeInTheDocument();
      });
      expect(screen.getByRole('button', { name: /In-App Notifications/i })).toBeInTheDocument();
      expect(screen.getByTestId('unread-alerts-badge')).toHaveTextContent('2');
    });

    it('opens Data Management dropdown, navigates to child pages, and closes on selection or outside click', () => {
      render(
        <Header status="connected" currentTab="dashboard" onSelectTab={mockOnSelectTab} />
      );

      const dataBtn = screen.getByRole('button', { name: /Data Management/i });
      fireEvent.click(dataBtn);

      const expectedDataItems = [
        ['Warehouses', 'warehouses'],
        ['Supplies', 'supplies'],
        ['Inventory', 'inventory'],
        ['Villages', 'villages'],
        ['Demand', 'demands'],
      ];
      expectedDataItems.forEach(([label]) => {
        expect(screen.getByRole('menuitem', { name: label })).toBeInTheDocument();
      });

      // Clicking a child navigates and closes the dropdown
      fireEvent.click(screen.getByRole('menuitem', { name: 'Warehouses' }));
      expect(mockOnSelectTab).toHaveBeenCalledWith('warehouses');
      expect(screen.queryByRole('menu', { name: /Data Management Menu/i })).not.toBeInTheDocument();

      // Re-open and close on outside click
      fireEvent.click(dataBtn);
      expect(screen.getByRole('menu', { name: /Data Management Menu/i })).toBeInTheDocument();
      fireEvent.mouseDown(document.body);
      expect(screen.queryByRole('menu', { name: /Data Management Menu/i })).not.toBeInTheDocument();
    });

    it('opens Disaster Response dropdown and navigates to Monitoring, Intelligence, and Alerts', () => {
      render(
        <Header status="connected" currentTab="dashboard" onSelectTab={mockOnSelectTab} />
      );

      const disasterBtn = screen.getByRole('button', { name: /Disaster Response/i });
      fireEvent.click(disasterBtn);

      expect(screen.getByRole('menuitem', { name: 'Disaster Monitoring' })).toBeInTheDocument();
      expect(screen.getByRole('menuitem', { name: 'India Disaster Intelligence' })).toBeInTheDocument();
      expect(screen.getByRole('menuitem', { name: 'Emergency Alerts' })).toBeInTheDocument();

      fireEvent.click(screen.getByRole('menuitem', { name: 'India Disaster Intelligence' }));
      expect(mockOnSelectTab).toHaveBeenCalledWith('intelligence');
    });

    it('highlights both the active child page and its parent dropdown', () => {
      render(
        <Header status="connected" currentTab="warehouses" onSelectTab={mockOnSelectTab} />
      );

      const dataBtn = screen.getByRole('button', { name: /Data Management/i });
      expect(dataBtn).toHaveClass('active');

      fireEvent.click(dataBtn);
      expect(screen.getByRole('menuitem', { name: 'Warehouses' })).toHaveClass('active');
    });

    it('invokes onSelectTab when a navigation button is clicked', () => {
      render(
        <Header status="connected" currentTab="dashboard" onSelectTab={mockOnSelectTab} />
      );

      const optimizationBtn = screen.getAllByRole('button', { name: /Optimization/i })[0];
      fireEvent.click(optimizationBtn);

      expect(mockOnSelectTab).toHaveBeenCalledWith('optimization');
    });

    it('clicking brand wrapper navigates back to landing page', () => {
      render(
        <Header status="connected" currentTab="optimization" onSelectTab={mockOnSelectTab} />
      );

      const brandLogo = screen.getByText('ReliefOpt');
      fireEvent.click(brandLogo);

      expect(mockOnSelectTab).toHaveBeenCalledWith('landing');
    });
  });

  describe('LandingPage Navigation', () => {
    it('renders hero title and triggers dashboard navigation callback', () => {
      const mockExplore = vi.fn();
      render(<LandingPage onExploreDashboard={mockExplore} />);

      const heroHeading = screen.getByRole('heading', { level: 1 });
      expect(heroHeading).toBeInTheDocument();

      const exploreBtn = screen.getByRole('button', { name: /Explore.*Dashboard/i });
      fireEvent.click(exploreBtn);
      expect(mockExplore).toHaveBeenCalled();
    });

    it('renders secondary CTA link to distribution pipeline workflow section', () => {
      render(<LandingPage onExploreDashboard={vi.fn()} />);

      const pipelineLink = screen.getByRole('link', { name: /View Distribution Pipeline/i });
      expect(pipelineLink).toBeInTheDocument();
      expect(pipelineLink).toHaveAttribute('href', '#workflow');
    });
  });
});
