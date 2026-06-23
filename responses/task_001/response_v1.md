FILE: src/components/Customer.tsx
```tsx
import React from 'react';

export const Customer = () => {
  return (
    <div className="customer-card">
      <h3>Customer Information</h3>
      <p>Loaded from Mock AI Software Factory</p>
    </div>
  );
};
```

FILE: src/pages/CustomerPage.tsx
```tsx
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
```