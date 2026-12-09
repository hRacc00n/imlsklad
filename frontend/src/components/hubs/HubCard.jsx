import { ArrowUpRight } from 'lucide-react';
import './HubCard.css';

function HubCard({ name, subtitle, icon: Icon, tone = 'blue', count = 0, onClick }) {
  const isComponent = typeof Icon === 'function' || (typeof Icon === 'object' && Icon !== null);

  return (
    <button type="button" className="hub-card" onClick={onClick}>
      <div className="hub-card-top">
        <div className={`hub-icon-tile tone-${tone}`}>
          {isComponent ? <Icon size={20} strokeWidth={2.1} /> : <span>{Icon}</span>}
        </div>
        <div className="hub-card-right">
          <span className={`hub-count tabular-nums ${count > 0 ? 'has-items' : ''}`}>
            {count}
          </span>
          <ArrowUpRight size={16} className="hub-arrow" />
        </div>
      </div>

      <div className="hub-card-body">
        <span className="hub-name">{name}</span>
        {subtitle && <span className="hub-subtitle">{subtitle}</span>}
      </div>
    </button>
  );
}

export default HubCard;
