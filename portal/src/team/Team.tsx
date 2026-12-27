import { type SubmitEvent, useCallback, useState } from "react";
import { useNavigate, useParams } from "react-router";

import {
  addMember,
  changeRole,
  type Choice,
  loadTeam,
  type Member,
  removeMember,
} from "../api";
import { Problem } from "../Problem";
import { SaveProblem } from "../SaveProblem";
import { Field } from "../ui/Field";
import { Loading, Page } from "../ui/Page";
import { Pane } from "../ui/Pane";
import { Question } from "../ui/Question";
import { useNotify } from "../ui/useNotify";
import { useLoad } from "../useLoad";
import { useSave } from "../useSave";
import { Roles } from "./Roles";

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
  const notify = useNotify();

  if (loaded.state === "failed") {
    return (
      <Page title="Team">
        <Pane className="narrow">
          <Problem error={loaded.error} retry={reload} />
        </Pane>
      </Page>
    );
  }

  const page = loaded.state === "loading" ? loaded.last : loaded.value;

  if (page === undefined) {
    return <Loading title="Team" />;
  }

  function finish(text: string) {
    notify(text);
    reload();
  }

  return (
    <Page
      title="Team"
      details={{
        title: "Add a person",
        children: (
          <NewPerson
            businessId={businessId}
            roles={page.choices.roles}
            reload={reload}
            done={finish}
          />
        ),
      }}
    >
      <Pane
        title="People"
        action={<span className="muted">{page.members.length}</span>}
      >
        <ul>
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
      </Pane>
      <Roles />
    </Page>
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
  const [saveRole, isSavingRole, roleError] = useSave();
  const [remove, isRemoving, removeError] = useSave();
  const { email, is_you: isYou } = member;

  return (
    <article className="person" aria-label={email}>
      <span className="letter" aria-hidden="true">
        {email.charAt(0).toUpperCase()}
      </span>
      <p>
        <strong>{email}</strong>
        {isYou && <span className="muted">You</span>}
      </p>
      <select
        aria-label={`Role of ${email}`}
        value={role}
        onChange={(event) => {
          setRole(event.target.value);
        }}
      >
        <RoleOptions roles={roles} />
      </select>
      <button
        type="button"
        className="link"
        onClick={() => {
          setIsAsking(true);
        }}
      >
        {isYou ? "Leave" : "Remove"}
      </button>
      {role !== member.role && (
        <div className="actions">
          <button
            type="button"
            className="button primary small"
            disabled={isSavingRole}
            onClick={() => {
              saveRole(
                () => changeRole(businessId, member, role),
                () => {
                  done(`The role of ${email} was changed.`);
                },
              );
            }}
          >
            Save this role
          </button>
          <button
            type="button"
            className="button small"
            onClick={() => {
              setRole(member.role);
            }}
          >
            Undo
          </button>
          <SaveProblem error={roleError} reload={reload} />
        </div>
      )}
      {isAsking && (
        <Question
          title={isYou ? "Leave this business?" : "Remove this person?"}
          confirm={isYou ? "Leave it" : "Remove them"}
          keep={isYou ? "Stay" : "Keep them"}
          isSaving={isRemoving}
          error={removeError}
          reload={reload}
          no={() => {
            setIsAsking(false);
          }}
          yes={() => {
            remove(
              () => removeMember(businessId, member),
              () => {
                done(`Removed: ${email}.`);
              },
            );
          }}
        >
          {isYou
            ? "Only another owner can add you again."
            : `${email} loses access at once.`}
        </Question>
      )}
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
    <form
      className="section panel-form"
      onSubmit={submit}
      aria-label="Add a person"
    >
      <p className="muted">
        They need to have signed in to Instead once.
      </p>
      <Field label="Email">
        {(control) => (
          <input
            {...control}
            name="email"
            type="email"
            required
            autoComplete="off"
          />
        )}
      </Field>
      <Field label="Role">
        {(control) => (
          // The role that may do the least.
          <select {...control} name="role" defaultValue="staff">
            <RoleOptions roles={roles} />
          </select>
        )}
      </Field>
      <SaveProblem error={error} reload={reload} />
      <div className="actions">
        <button type="submit" className="button primary" disabled={isSaving}>
          {isSaving ? "Adding…" : "Add to the team"}
        </button>
      </div>
    </form>
  );
}

function RoleOptions({ roles }: { roles: Choice[] }) {
  return roles.map(({ value, label }) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));
}
