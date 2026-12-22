module.exports = {
  content: ["./index.html"],
  safelist: [
    { pattern: /(col|row)-(span|start|end)-.+/ },
    { pattern: /grid-cols-.+/ },
    { pattern: /gap-.+/ },
    'grid', 'flex', 'flex-col', 'flex-row', 'flex-1', 'flex-shrink-0', 'hidden',
    'min-h-0', 'min-w-0', 'w-full', 'h-full',
    'col-span-1', 'col-span-2', 'col-span-3', 'col-span-4', 'col-span-5', 'col-span-6',
    'col-span-7', 'col-span-8', 'col-span-9', 'col-span-12', 'col-span-full',
    'grid-cols-1', 'grid-cols-2', 'grid-cols-3', 'grid-cols-4', 'grid-cols-12',
    'bg-red-600', 'bg-red-500', 'bg-orange-500', 'bg-cyan-400', 'bg-cyan-500',
    'bg-emerald-400', 'bg-emerald-500', 'bg-green-500', 'bg-yellow-400', 'bg-blue-500',
    'border-red-500', 'border-orange-500', 'border-cyan-400', 'border-cyan-500',
    'border-emerald-400', 'border-emerald-500', 'border-emerald-500/70', 'bg-emerald-950/40',
    'border-cyan-500/70', 'bg-cyan-950/40',
    'bg-emerald-500/20', 'text-emerald-300', 'border-emerald-500/30',
    'bg-red-500/20', 'text-red-300', 'border-red-500/30',
    'bg-blue-500/20', 'text-blue-300', 'border-blue-500/30',
    'bg-purple-500/20', 'text-purple-300', 'border-purple-500/30',
    'bg-amber-500/20', 'text-amber-300', 'border-amber-500/30',
    'opacity-25', 'opacity-30', 'pointer-events-none', 'cursor-not-allowed',
    'bg-[#1b2133]', 'text-gray-200', 'border-[#2b3450]', 'hover:text-white'
  ],
  theme: {
    extend: {},
  },
  plugins: [],
}
