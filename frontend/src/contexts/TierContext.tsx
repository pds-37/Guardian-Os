import React, { createContext, useContext, useState, ReactNode } from 'react';

type TierMode = 'PERSONAL' | 'ENTERPRISE';

interface TierContextType {
  tier: TierMode;
  setTier: (tier: TierMode) => void;
  toggleTier: () => void;
}

const TierContext = createContext<TierContextType | undefined>(undefined);

export function TierProvider({ children }: { children: ReactNode }) {
  const [tier, setTier] = useState<TierMode>('ENTERPRISE');

  const toggleTier = () => {
    setTier(prev => prev === 'PERSONAL' ? 'ENTERPRISE' : 'PERSONAL');
  };

  return (
    <TierContext.Provider value={{ tier, setTier, toggleTier }}>
      {children}
    </TierContext.Provider>
  );
}

export function useTier() {
  const context = useContext(TierContext);
  if (context === undefined) {
    throw new Error('useTier must be used within a TierProvider');
  }
  return context;
}
