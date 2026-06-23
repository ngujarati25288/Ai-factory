import React from 'react';
import { Customer } from '../components/Customer';

export const CustomerPage = () => {
  try {
    return (
      <div className="page-container">
        <h2>Customer Dashboard</h2>
        <Customer />
      </div>
    );
  } catch (error) {
    console.error("Failed to load dashboard page:", error);
    return <div>Error loading customer dashboard.</div>;
  }
};
