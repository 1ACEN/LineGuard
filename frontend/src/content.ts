export const chapters = [
  'Overview',
  'Cutaway',
  'Exploded view',
  'Process flow',
  'Wireframe',
  'Anomaly',
  'Reassembly',
]
export const machines = [
  {
    name: 'Steam Boiler',
    text: [
      [
        'Industrial',
        'Steam Boiler',
        'A water-tube boiler uses heat from combustion to turn feedwater into high-pressure steam.',
      ],
      [
        'Inside the',
        'furnace',
        'The casing slides away to reveal the water walls. Heat from the furnace passes through the steel tubes into the water.',
      ],
      [
        'Boiler',
        'assemblies',
        'The steam drum lifts above the water drum. The burner, tube banks and heat recovery equipment separate along their mounting axes.',
      ],
      [
        'From water',
        'to steam',
        'Follow cool feedwater in blue and heated gas in amber. Steam rises through the tubes and leaves the upper drum through the outlet.',
      ],
      [
        'Tube',
        'geometry',
        'Trace the bends in the water walls and the stacked coils behind them. These surfaces exchange heat without mixing the gas and water.',
      ],
      [
        'Steam',
        'overheating',
        'The simulated outlet temperature rises above its usual range. The red pulse marks the affected pipe and temperature sensor.',
      ],
      [
        'Back in',
        'service',
        'The assembly closes and the simulated outlet temperature returns to its usual range. Inspect a reading or replay the tour.',
      ],
    ],
    metrics: [
      ['Steam pressure', 'MPa', 8.42, 2],
      ['Feedwater temperature', '°C', 183.7, 1],
      ['Steam temperature', '°C', 538.4, 1],
      ['Water level', '%', 64.5, 1],
      ['Fuel consumption', 't/h', 12.6, 1],
      ['Thermal efficiency', '%', 91.2, 1],
      ['Anomaly score', '', 0.03, 2],
    ],
    markers: [0, 1, 4, 2, 3, 2, 0],
  },
  {
    name: 'Chemical Reactor',
    text: [
      [
        'Chemical',
        'Reactor',
        'A motor-driven agitator mixes reactants inside a pressure vessel while a thermal jacket regulates the temperature.',
      ],
      [
        'Inside the',
        'vessel',
        'The drive lifts with the upper head as the outer shell opens. A coiled jacket surrounds the inner reaction chamber.',
      ],
      [
        'Reactor',
        'assemblies',
        'The motor and gearbox rise above the agitator. Two impellers share a central shaft, with stationary baffles along the vessel wall.',
      ],
      [
        'Mixing and',
        'heat transfer',
        'Follow the inlet streams, circulation around the impellers and discharge below. Blue traces the cooling circuit. Amber marks warmer fluid.',
      ],
      [
        'Vessel',
        'geometry',
        'Inspect the bolted head, concentric vessel walls and jacket. The support frame leaves clearance for the product outlet.',
      ],
      [
        'Excess',
        'vibration',
        'The simulated vibration reading increases at the agitator motor. The red pulse identifies the drive for investigation.',
      ],
      [
        'Back in',
        'service',
        'The vessel closes, the drive settles into place and the simulated vibration returns to its usual range.',
      ],
    ],
    metrics: [
      ['Reactor temperature', '°C', 84.6, 1],
      ['Internal pressure', 'bar', 3.24, 2],
      ['Liquid level', '%', 72.3, 1],
      ['Agitator speed', 'rpm', 180, 0],
      ['Motor vibration', 'mm/s', 1.24, 2],
      ['Jacket temperature', '°C', 61.2, 1],
      ['Anomaly score', '', 0.02, 2],
    ],
    markers: [1, 5, 3, 0, 2, 4, 1],
  },
] as const

export function readings(id: number, tick: number, alert: boolean) {
  return machines[id].metrics.map(([label, unit, base, digits], index) => {
    const warning = alert && (index === 6 || index === (id ? 4 : 2))
    const value = warning ? (index === 6 ? 0.94 : id ? 8.7 : 592) : base
    const variability = index === 6 ? 0.009 : Math.max(0.018, value * 0.005)
    const sample = (t: number) =>
      value + variability * (Math.sin(t * 0.58 + index) + Math.sin(t * 1.54 + index) * 0.31)
    const points = Array.from(
      { length: 28 },
      (_, i) => i * 3 + ',' + (14 - (8 * (sample(tick - 27 + i) - value)) / variability),
    ).join(' ')
    return { label, unit, value: sample(tick).toFixed(digits), points, warning }
  })
}
