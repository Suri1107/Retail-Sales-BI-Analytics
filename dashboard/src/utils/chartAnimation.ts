import { useReducedMotion } from 'framer-motion';

export const CHART_ANIM = {
  isAnimationActive: true,
  animationDuration: 600,
  animationEasing: 'ease-out' as const,
};

export const CHART_ANIM_DISABLED = {
  isAnimationActive: false,
  animationDuration: 0,
  animationEasing: 'ease-out' as const,
};

/**
 * Returns Recharts series animation props (~600ms ease-out),
 * automatically disabling animation when OS prefers-reduced-motion is set.
 */
export function useChartAnimationProps() {
  const shouldReduceMotion = useReducedMotion();
  return shouldReduceMotion ? CHART_ANIM_DISABLED : CHART_ANIM;
}
