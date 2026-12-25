import {
  type SubmitEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { useNavigate, useParams } from "react-router";

import {
  addMember,
  changeRole,
  type Choice,
  loadTeam,
  type Member,
  removeMember,
} from "./api";
import { Problem } from "./Problem";
import { SaveProblem } from "./SaveProblem";
import { useLoad } from "./useLoad";
import { useSave } from "./useSave";

interface Props {
  // The own businesses and roles, which can change here too.
  reloadBusinesses: () => void;
}

export function Team({ reloadBusinesses }: Props) {
  const { businessId = "" } = useParams();

  // The key makes sure that nothing stays from another business.
  return (
    <TeamOf
      key={businessId}
      businessId={businessId}
      reloadBusinesses={reloadBusinesses}
    />
  );
}

function TeamOf({ businessId, reloadBusinesses }: Props & { businessId: string }) {
  const navigate = useNavigate();
  const load = useCallback(
    (signal: AbortSignal) => loadTeam(businessId, signal),
    [businessId],
  );
  const [loaded, reload] = useLoad(load);
  const [message, setMessage] = useState({ text: "" });
  const status = useRef<HTMLParagraphElement>(null);

  // The button that was used is gone, so a keyboard goes on from here.
  useEffect(() => {
    if (message.text !== "") {
      status.current?.focus();
    }
  }, [message]);

  if (loaded.state === "failed") {
    return <Problem error={loaded.error} retry={reload} />;
  }

  const page = loaded.state === "loading" ? loaded.last : loaded.value;

  if (page === undefined) {
    return <p role="status">Loading your team…</p>;
  }

  function finish(text: string) {
    setMessage({ text });
    reload();
  }

  return (
    <>
      <title>Your team | Instead for business</title>
      <h1>Who works on {page.business.name}</h1>
      <p>
        Owners can do everything here. Managers see what people can’t find and
        change what you offer, but not the team. Staff only take the codes of
        limited offers.
      </p>
      <p role="status" tabIndex={-1} ref={status} className="saved">
        {message.text}
      </p>
      <section>
        <h2>People</h2>
        <ul className="offers members">
          {page.members.map((member) => (
            // Another role starts again, without an old question or error.
            <li key={`${member.user_id} ${member.role}`}>
              <Person
                businessId={businessId}
                member={member}
                roles={page.choices.roles}
                reload={reload}
                done={(text) => {
                  if (member.is_you) {
                    // This page may be closed to them now.
                    void navigate("/");
                    reloadBusinesses();
                  } else {
                    finish(text);
                  }
                }}
              />
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h2>Add a person</h2>
        <NewPerson
          businessId={businessId}
          roles={page.choices.roles}
          reload={reload}
          done={finish}
        />
      </section>
    </>
  );
}

interface PersonProps {
  businessId: string;
  member: Member;
  roles: Choice[];
  done: (message: string) => void;
  reload: () => void;
}

function Person({ businessId, member, roles, done, reload }: PersonProps) {
  const [role, setRole] = useState<string>(member.role);
  const [isAsking, setIsAsking] = useState(false);
  const [save, isSaving, error] = useSave();
  const { email } = member;

  return (
    <article aria-label={email}>
      <h3>
        {email}
        {member.is_you && " (you)"}
      </h3>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        {isAsking ? (
          <>
            <p>
              {member.is_you
                ? "Leave this business? Only another owner can add you again."
                : "Remove this person? They lose access at once."}
            </p>
            <button
              type="button"
              disabled={isSaving}
              onClick={() => {
                save(
                  () => removeMember(businessId, member),
                  () => {
                    done(`Removed: ${email}.`);
                  },
                );
              }}
            >
              {member.is_you ? "Leave" : "Remove them"}
            </button>
            <button
              type="button"
              autoFocus
              onClick={() => {
                setIsAsking(false);
              }}
            >
              {member.is_you ? "Stay" : "Keep them"}
            </button>
          </>
        ) : (
          <>
            <select
              aria-label={`Role of ${email}`}
              value={role}
              onChange={(event) => {
                setRole(event.target.value);
              }}
            >
              <Roles roles={roles} />
            </select>
            {role !== member.role && (
              <button
                type="button"
                className="main"
                disabled={isSaving}
                onClick={() => {
                  save(
                    () => changeRole(businessId, member, role),
                    () => {
                      done(`The role of ${email} was changed.`);
                    },
                  );
                }}
              >
                Save this role
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setIsAsking(true);
              }}
            >
              {member.is_you ? "Leave" : "Remove"}
            </button>
          </>
        )}
      </div>
    </article>
  );
}

interface NewPersonProps {
  businessId: string;
  roles: Choice[];
  done: (message: string) => void;
  reload: () => void;
}

function NewPerson({ businessId, roles, done, reload }: NewPersonProps) {
  const [save, isSaving, error] = useSave();

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const email = data.get("email") as string;

    save(
      () => addMember(businessId, email, data.get("role") as string),
      () => {
        form.reset();
        done(`Added: ${email}.`);
      },
    );
  }

  return (
    <form className="edit card" onSubmit={submit} aria-label="Add a person">
      <p>They have to sign in to Instead once before you can add them.</p>
      <label>
        Email
        <input name="email" type="email" required autoComplete="off" />
      </label>
      <label>
        Role
        {/* The role that may do the least. */}
        <select name="role" defaultValue="staff">
          <Roles roles={roles} />
        </select>
      </label>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        <button type="submit" className="main" disabled={isSaving}>
          {isSaving ? "Adding…" : "Add this person"}
        </button>
      </div>
    </form>
  );
}

function Roles({ roles }: { roles: Choice[] }) {
  return roles.map(({ value, label }) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));
}
