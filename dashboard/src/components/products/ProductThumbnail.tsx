import React from 'react';
import {
  AlarmClock,
  Coffee,
  Dumbbell,
  Lamp,
  Package,
  ShoppingBag,
  Sofa,
  Sparkles,
  Utensils,
} from 'lucide-react';

interface ProductThumbnailProps {
  stockCode?: string | null;
  description?: string | null;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

const FALLBACK_GRADIENTS = [
  'from-blue-500/15 to-indigo-500/20 text-[#2855B8] dark:text-blue-400 border-blue-500/25',
  'from-teal-500/15 to-emerald-500/20 text-teal-700 dark:text-teal-400 border-teal-500/25',
  'from-violet-500/15 to-purple-500/20 text-violet-700 dark:text-violet-400 border-violet-500/25',
  'from-amber-500/15 to-orange-500/20 text-amber-700 dark:text-amber-400 border-amber-500/25',
  'from-rose-500/15 to-pink-500/20 text-rose-700 dark:text-rose-400 border-rose-500/25',
  'from-cyan-500/15 to-sky-500/20 text-cyan-700 dark:text-cyan-400 border-cyan-500/25',
];

function hashStockCode(code: string): number {
  let h = 0;
  for (let i = 0; i < code.length; i++) {
    h = (h * 31 + code.charCodeAt(i)) | 0;
  }
  return Math.abs(h);
}

function resolveCategoryVisual(description: string, stockCode: string): {
  Icon: React.ComponentType<{ className?: string }>;
  tone: string;
} {
  const d = description.toLowerCase();

  if (/(tea|cup|saucer|teapot|coffee|espresso|moka|flask|bottle|infuser|frother)/.test(d)) {
    return {
      Icon: Coffee,
      tone: 'from-amber-500/20 to-orange-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',
    };
  }
  if (/(skillet|baking|cake|board|spice|jar|scale|storage|jam|kitchen|pan|bowl|mug)/.test(d)) {
    return {
      Icon: Utensils,
      tone: 'from-emerald-500/20 to-teal-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
    };
  }
  if (/(lamp|light|t-light|lantern|candle|diffuser|heart|chalkboard|doormat|bunting|ornament|christmas|bauble)/.test(d)) {
    return {
      Icon: Lamp,
      tone: 'from-yellow-500/20 to-amber-500/15 text-amber-700 dark:text-yellow-300 border-yellow-500/30',
    };
  }
  if (/(bag|lunch|shopper|tote|towel|case|jewellery)/.test(d)) {
    return {
      Icon: ShoppingBag,
      tone: 'from-pink-500/20 to-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30',
    };
  }
  if (/(blanket|linen|throw|hot water|organizer|tray|cushion|pillow)/.test(d)) {
    return {
      Icon: Sofa,
      tone: 'from-indigo-500/20 to-blue-500/15 text-[#2855B8] dark:text-blue-300 border-blue-500/30',
    };
  }
  if (/(yoga|mat|fitness|gym)/.test(d)) {
    return {
      Icon: Dumbbell,
      tone: 'from-cyan-500/20 to-sky-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/30',
    };
  }
  if (/(clock|alarm|watch)/.test(d)) {
    return {
      Icon: AlarmClock,
      tone: 'from-slate-500/20 to-zinc-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30',
    };
  }
  if (/(doll|playhouse|pencil|crayon|skittles|plaster|toy|gift|party)/.test(d)) {
    return {
      Icon: Sparkles,
      tone: 'from-violet-500/20 to-fuchsia-500/15 text-violet-700 dark:text-violet-300 border-violet-500/30',
    };
  }

  const idx = hashStockCode(stockCode || description || 'SKU') % FALLBACK_GRADIENTS.length;
  return {
    Icon: Package,
    tone: FALLBACK_GRADIENTS[idx],
  };
}

export const ProductThumbnail: React.FC<ProductThumbnailProps> = ({
  stockCode = '',
  description = '',
  size = 'md',
  className = '',
}) => {
  const { Icon, tone } = resolveCategoryVisual(description || '', stockCode || '');
  const boxCls =
    size === 'sm'
      ? 'w-8 h-8 rounded-lg'
      : size === 'lg'
      ? 'w-11 h-11 rounded-xl'
      : 'w-9 h-9 rounded-xl';
  const iconCls = size === 'sm' ? 'w-4 h-4' : size === 'lg' ? 'w-5 h-5' : 'w-4 h-4';

  return (
    <div
      className={`bg-gradient-to-br border flex items-center justify-center shrink-0 shadow-2xs ${boxCls} ${tone} ${className}`}
      title={description || stockCode || 'Product'}
    >
      <Icon className={iconCls} />
    </div>
  );
};
