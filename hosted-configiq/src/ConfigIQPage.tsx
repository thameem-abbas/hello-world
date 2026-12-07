import React, { useState } from 'react';
import { Button, Title } from '@patternfly/react-core';

declare const CONFIGIQ_URL: string;

export default function ConfigIQPage() {
  const [frameKey, setFrameKey] = useState(0);
  return (
    <section aria-label="ConfigIQ" style={{ display: 'flex', flexDirection: 'column', height: 'calc(100dvh - 120px)', minHeight: 480, padding: 16, gap: 12 }}>
      <header style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 16 }}>
        <Title headingLevel="h1">ConfigIQ</Title>
        <a href={CONFIGIQ_URL} target="_blank" rel="noopener noreferrer">Sign in / open in new tab</a>
        <Button variant="secondary" onClick={() => setFrameKey(value => value + 1)}>Reload embedded page</Button>
      </header>
      <p style={{ margin: 0 }}>
        First visit: sign in to ConfigIQ in the new tab, then reload the embedded page.
      </p>
      <iframe
        key={frameKey}
        title="ConfigIQ inference sizing"
        src={CONFIGIQ_URL}
        referrerPolicy="no-referrer"
        allow="clipboard-write"
        style={{ flex: 1, width: '100%', minHeight: 360, border: 0 }}
      />
    </section>
  );
}
