import React, { useEffect, useRef, useState } from 'react';
import cytoscape from 'cytoscape';
import { Network, Database, Cpu, X } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { fetchGraphTopology } from '../api/client';
import { motion, AnimatePresence } from 'framer-motion';

const containerVariants = {
  hidden: { opacity: 0, y: 20 },
  show: { opacity: 1, y: 0, transition: { duration: 0.4 } }
};

export default function GraphView() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [selectedNode, setSelectedNode] = useState<any>(null);

  const { data: elements, isLoading, isError } = useQuery({
    queryKey: ['graph'],
    queryFn: fetchGraphTopology,
    refetchInterval: 15000
  });

  useEffect(() => {
    if (!containerRef.current || !elements) return;

    const cy = cytoscape({
      container: containerRef.current,
      elements: elements,
      style: [
        {
          selector: 'node[type="Agent"]',
          style: {
            'background-color': '#00f0ff',
            'label': 'data(label)',
            'color': '#fff',
            'text-valign': 'bottom',
            'text-margin-y': 8,
            'font-family': 'Outfit, sans-serif',
            'font-size': 12,
            'text-outline-width': 2,
            'text-outline-color': '#030014'
          }
        },
        {
          selector: 'node[type="Tool"]',
          style: {
            'background-color': '#ff0055',
            'shape': 'diamond',
            'label': 'data(label)',
            'color': '#fff',
            'text-valign': 'bottom',
            'text-margin-y': 8,
            'font-family': 'Outfit, sans-serif',
            'font-size': 12,
            'text-outline-width': 2,
            'text-outline-color': '#030014'
          }
        },
        {
          selector: 'edge',
          style: {
            'width': 2,
            'line-color': 'rgba(255,255,255,0.1)',
            'target-arrow-color': 'rgba(255,255,255,0.4)',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            'label': 'data(label)',
            'font-size': 10,
            'color': '#8b92a5',
            'text-background-opacity': 1,
            'text-background-color': '#030014',
            'text-background-padding': '2px',
            'arrow-scale': 1.5
          }
        }
      ],
      layout: {
        name: 'circle',
        padding: 50
      }
    });

    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      setSelectedNode(node.data());
    });

    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        setSelectedNode(null);
      }
    });

    return () => {
      cy.destroy();
    };
  }, [elements]);

  if (isError) return <p role="alert">Unable to load inspection history.</p>;
  if (isLoading) {
    return <div style={{ padding: '2rem' }}><h3 className="page-title">Loading Topology...</h3></div>;
  }

  return (
    <motion.div variants={containerVariants} initial="hidden" animate="show" style={{ paddingBottom: '32px', position: 'relative' }}>
      <div className="page-header">
        <h1 className="page-title">Agent activity graph</h1>
      </div>

      <div className="glass-panel" style={{ padding: 0, overflow: 'hidden', position: 'relative' }}>
        <div style={{ padding: '24px 32px', display: 'flex', alignItems: 'center', gap: '12px', borderBottom: '1px solid var(--border-subtle)', position: 'absolute', top: 0, left: 0, width: '100%', zIndex: 1, background: 'rgba(5,5,17,0.8)', backdropFilter: 'blur(10px)' }}>
          <Network size={24} color="var(--primary)" style={{ filter: 'drop-shadow(0 0 10px var(--primary-glow))' }} />
          <h2 style={{ fontSize: '1.2rem', fontWeight: 700, margin: 0 }}>Recent inspections by tool</h2>
        </div>

        <div
          ref={containerRef}
          className="graph-viewport"
        />

        {/* Legend */}
        <div style={{ position: 'absolute', bottom: 20, left: 20, background: 'rgba(0,0,0,0.6)', padding: '16px', borderRadius: '12px', border: '1px solid rgba(255,255,255,0.1)', backdropFilter: 'blur(10px)' }}>
          <div style={{ textTransform: 'uppercase', color: 'var(--text-muted)', fontWeight: 'bold', fontSize: '0.75rem', letterSpacing: '0.05em', marginBottom: '8px' }}>Legend</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <div style={{ width: 12, height: 12, background: '#00f0ff', borderRadius: '50%', boxShadow: '0 0 8px var(--primary-glow)' }} />
              <span style={{ fontSize: '0.85rem' }}>Agent Entity</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <div style={{ width: 12, height: 12, background: '#ff0055', transform: 'rotate(45deg)', boxShadow: '0 0 8px var(--danger-glow)' }} />
              <span style={{ fontSize: '0.85rem' }}>Tool / API</span>
            </div>
          </div>
        </div>
      </div>

      <details className="hint">
        <summary>Inspection list &middot; includes denied attempts</summary>
        <ul style={{ paddingLeft: 20 }}>
          {elements?.filter((item: any) => item.data.source).map(({ data }: any) =>
            <li key={data.id}>{data.source} &rarr; {data.target} &middot; {data.label}</li>)}
        </ul>
      </details>
      <AnimatePresence>
        {selectedNode && (
          <motion.div
            initial={{ x: 400 }}
            animate={{ x: 0 }}
            exit={{ x: 400 }}
            transition={{ type: 'spring', damping: 25, stiffness: 200 }}
            style={{
              position: 'fixed',
              top: 0,
              right: 0,
              width: '400px',
              height: '100vh',
              background: 'rgba(5, 5, 17, 0.9)',
              backdropFilter: 'blur(20px)',
              borderLeft: '1px solid var(--border-subtle)',
              zIndex: 100,
              padding: '32px',
              boxShadow: '-10px 0 30px rgba(0,0,0,0.5)',
              display: 'flex',
              flexDirection: 'column',
              overflowY: 'auto'
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                {selectedNode.type === 'Agent' ? <Cpu color="var(--primary)" /> : <Database color="var(--accent)" />}
                <h3 style={{ fontSize: '1.5rem', margin: 0 }}>{selectedNode.label}</h3>
              </div>
              <button aria-label="Close graph details" onClick={() => setSelectedNode(null)} style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', display: 'flex', padding: '4px' }}>
                <X size={24} />
              </button>
            </div>

            <hr style={{ border: 'none', borderTop: '1px solid rgba(255,255,255,0.05)', margin: '0 0 24px 0' }} />

            <div style={{ textTransform: 'uppercase', color: 'var(--text-muted)', fontSize: '0.8rem', fontWeight: 600, letterSpacing: '0.05em', marginBottom: '8px' }}>Entity Type</div>
            <div style={{ fontSize: '1.1rem', marginBottom: '24px' }}>{selectedNode.type}</div>

            <div style={{ textTransform: 'uppercase', color: 'var(--text-muted)', fontSize: '0.8rem', fontWeight: 600, letterSpacing: '0.05em', marginBottom: '8px' }}>Raw Metadata</div>
            <div style={{ background: 'rgba(0,0,0,0.4)', padding: '16px', borderRadius: '12px', border: '1px solid rgba(255,255,255,0.05)', overflowX: 'auto' }}>
              <pre style={{ margin: 0, color: '#a0aabf', fontSize: '13px', whiteSpace: 'pre-wrap', fontFamily: '"Space Mono", monospace' }}>
                {JSON.stringify(selectedNode, null, 2)}
              </pre>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}
