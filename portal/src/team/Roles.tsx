import type { MyBusiness } from "../api";
import { Icon } from "../Icon";
import { ROLES } from "../parts";
import { Pane } from "../ui/Pane";

type Role = MyBusiness["role"];

const ORDER: Role[] = ["staff", "manager", "owner"];
const LEADERS: Role[] = ["manager", "owner"];

// Only to read. The server decides, in app/businesses/permissions.py.
const TASKS: [string, Role[]][] = [
  ["Redeem codes", ORDER],
  ["See the market", LEADERS],
  ["Write and publish offers", LEADERS],
  ["Edit the catalog", LEADERS],
  ["Manage the team", ["owner"]],
];

/** What each role may do, for whoever gives one to a person. */
export function Roles() {
  return (
    <Pane title="What each role can do">
      <table className="roles">
        <thead>
          <tr>
            <th scope="col">
              <span className="sr-only">Task</span>
            </th>
            {ORDER.map((role) => (
              <th key={role} scope="col">
                {ROLES[role]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {TASKS.map(([task, roles]) => (
            <tr key={task}>
              <th scope="row">{task}</th>
              {ORDER.map((role) => (
                <td key={role}>
                  {roles.includes(role) ? (
                    <>
                      <Icon name="ok" />
                      <span className="sr-only">Yes</span>
                    </>
                  ) : (
                    <>
                      <span aria-hidden="true">–</span>
                      <span className="sr-only">No</span>
                    </>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Pane>
  );
}
