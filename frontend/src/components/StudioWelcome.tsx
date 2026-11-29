import { Image, LayoutGrid, SwatchBook } from 'lucide-react';

const ideas = [
  {
    title: 'Design a poster',
    description: 'Events, launches, and announcements',
    prompt: 'Create a poster for a design workshop with bold typography, a vibrant violet palette, and room for the event details.',
    icon: Image,
    color: 'violet',
  },
  {
    title: 'Explore a brand',
    description: 'Logos, palettes, and visual identity',
    prompt: 'Explore a visual identity for a modern coffee brand. Suggest a logo direction, a warm color palette, and a typography style.',
    icon: SwatchBook,
    color: 'rose',
  },
  {
    title: 'Plan a layout',
    description: 'Room layouts and floor plans',
    prompt: 'Help me plan a compact home office layout with natural light, a standing desk, and built-in storage.',
    icon: LayoutGrid,
    color: 'blue',
  },
] as const;

export default function StudioWelcome({ onChoose }: { onChoose: (prompt: string) => void }) {
  return (
    <div className="welcome">
      <section className="welcome-hero" aria-labelledby="welcome-title">
        <div className="welcome-copy">
          <h1 id="welcome-title">Bring your<br />ideas to life.</h1>
          <p>Describe what you want to make. CoD AI helps you shape the brief and explore design directions.</p>
        </div>
      </section>
      <section className="starter-section" aria-labelledby="starter-title">
        <h2 id="starter-title">Start with an idea</h2>
        <div className="starter-grid">
          {ideas.map(({ title, description, prompt, icon: Icon, color }) => (
            <button key={title} type="button" className="starter-card" onClick={() => onChoose(prompt)}>
              <span className={`studio-icon starter-icon starter-icon-${color}`}><Icon size={19} aria-hidden="true" /></span>
              <span className="starter-card-copy">
                <strong>{title}</strong>
                <span>{description}</span>
              </span>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
