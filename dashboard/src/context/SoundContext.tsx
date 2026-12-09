import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { soundEngine, SoundKind } from '../utils/sound';

const SOUND_STORAGE_KEY = 'retailbi_sound_enabled';

interface SoundContextValue {
  soundEnabled: boolean;
  setSoundEnabled: (enabled: boolean) => void;
  toggleSound: () => void;
  playSound: (kind?: SoundKind) => void;
}

const SoundContext = createContext<SoundContextValue>({
  soundEnabled: true,
  setSoundEnabled: () => {},
  toggleSound: () => {},
  playSound: () => {},
});

export const SoundProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [soundEnabled, setSoundEnabledState] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(SOUND_STORAGE_KEY);
      return saved === null ? true : saved === 'true';
    } catch {
      return true;
    }
  });

  const setSoundEnabled = useCallback((enabled: boolean) => {
    setSoundEnabledState(enabled);
    try {
      localStorage.setItem(SOUND_STORAGE_KEY, String(enabled));
    } catch {
      // Ignore storage failures
    }
  }, []);

  const toggleSound = useCallback(() => {
    setSoundEnabledState((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SOUND_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage failures
      }
      if (next) {
        soundEngine.play('toggle', true);
      }
      return next;
    });
  }, []);

  const playSound = useCallback(
    (kind: SoundKind = 'click') => {
      soundEngine.play(kind, soundEnabled);
    },
    [soundEnabled]
  );

  // Global delegated gesture listener for primary buttons, navigation & selects
  useEffect(() => {
    const handlePointerClick = (e: MouseEvent) => {
      if (!soundEnabled) return;
      const target = e.target as HTMLElement | null;
      if (!target) return;

      const interactive = target.closest('button, [role="button"], select') as HTMLElement | null;
      if (!interactive) return;
      if ((interactive as HTMLButtonElement).disabled) return;
      if (interactive.dataset.sound === 'none') return;

      const explicitKind = interactive.dataset.sound as SoundKind | undefined;
      if (explicitKind) {
        soundEngine.play(explicitKind, true);
        return;
      }

      // Infer appropriate soft tone based on button location / role
      if (interactive.closest('aside, nav')) {
        soundEngine.play('droplet', true);
      } else if (interactive.tagName === 'SELECT') {
        soundEngine.play('toggle', true);
      } else {
        soundEngine.play('click', true);
      }
    };

    document.addEventListener('click', handlePointerClick, true);
    return () => document.removeEventListener('click', handlePointerClick, true);
  }, [soundEnabled]);

  return (
    <SoundContext.Provider value={{ soundEnabled, setSoundEnabled, toggleSound, playSound }}>
      {children}
    </SoundContext.Provider>
  );
};

export const useSound = () => useContext(SoundContext);
