import { Link } from "react-router";

import {
  type CatalogLocation,
  type CatalogOffer,
  changeOffer,
  type Choice,
} from "../api";
import { useBusinessData } from "../BusinessData";
import { Icon } from "../Icon";
import { Pane } from "../ui/Pane";
import { AVAILABILITY, describeMoment, describePrice } from "../words";
import { Confirm } from "./Confirm";

interface Props {
  title: string;
  location: CatalogLocation;
  /** The item in the form beside the list. */
  shown: number | undefined;
}

export function Items({ title, location, shown }: Props) {
  const { business } = useBusinessData();
  const add = (
    <Link
      className="button small"
      to={`/${business.id}/catalog/add/${location.id}`}
    >
      Add an item
    </Link>
  );

  return (
    <Pane title={title} action={add}>
      {location.offers.length === 0 ? (
        <p className="pane-body soft">
          Nothing is known about what you sell here, so your business is not
          counted yet.
        </p>
      ) : (
        <ul>
          {location.offers.map((item) => (
            // A newer version starts again, without an old error.
            <li key={`${item.id} ${item.version}`}>
              <Item item={item} isShown={item.id === shown} />
            </li>
          ))}
        </ul>
      )}
    </Pane>
  );
}

function Item({ item, isShown }: { item: CatalogOffer; isShown: boolean }) {
  const { business, catalog } = useBusinessData();
  const { categories = [], needs = [] } = catalog?.choices ?? {};
  const name =
    categories.find(({ value }) => value === item.category)?.label ??
    item.category;
  const has = needs.filter(({ value }) => item.needs_met.includes(value));
  const lacks = needs.filter(({ value }) => item.needs_not_met.includes(value));
  const open = needs.filter(
    (need) => !has.includes(need) && !lacks.includes(need),
  );

  return (
    <article className={isShown ? "item is-shown" : "item"} aria-label={name}>
      <header className="between">
        <div>
          <h3>{name}</h3>
          <p className="muted">
            {item.price_cents === null ? (
              "No price yet"
            ) : (
              <b>{describePrice(item.price_cents)}</b>
            )}
            {item.availability !== "available" &&
              `, can people get it now: ${AVAILABILITY[item.availability].toLowerCase()}`}
            {item.confirmed_at !== null &&
              `, confirmed ${describeMoment(item.confirmed_at)}`}
          </p>
        </div>
        <Link
          className="button small"
          to={`/${business.id}/catalog/items/${item.id}`}
          aria-label={`Edit ${name}`}
        >
          Edit
        </Link>
      </header>
      {!item.is_known && (
        <Confirm
          answer="Yes, still right"
          send={() => changeOffer(String(business.id), item, item)}
          done={`Confirmed: ${name}.`}
        />
      )}
      <dl className="item-answers">
        <Answers name="You have" icon="ok" list={has} />
        <Answers name="You don’t have" icon="no" list={lacks} />
        <Answers name="Not answered" icon="ask" list={open} />
      </dl>
    </article>
  );
}

interface AnswersProps {
  name: string;
  icon: "ok" | "no" | "ask";
  list: Choice[];
}

function Answers({ name, icon, list }: AnswersProps) {
  return (
    <div className={`is-${icon}`}>
      <dt>{name}</dt>
      <dd>
        {list.length === 0 ? (
          <span className="is-empty">Nothing</span>
        ) : (
          list.map(({ value, label }) => (
            <span key={value}>
              <Icon name={icon} />
              {label}
            </span>
          ))
        )}
      </dd>
    </div>
  );
}
