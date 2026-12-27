# Contributing

Contributions are welcome through GitHub issues and pull requests.

Before submitting a change:

1. search existing issues and pull requests;
2. open or link an issue for non-trivial work;
3. create a focused branch;
4. follow the project’s modular architecture;
5. add or update tests;
6. run all quality checks;
7. document behavior and configuration changes;
8. submit a pull request into `main`.

A contribution should not be considered complete until its tests pass and its documentation accurately describes any new configuration, endpoint, migration, or user-visible behavior.

## Workflow

Direct commits to `main` are protected. Use a feature branch and pull request for every change.

### Create a branch

```bash
git checkout main
git pull origin main
git checkout -b feature/your-feature-name
```

### Make focused changes

Keep commits small and avoid mixing unrelated concerns.

```bash
git add <changed-files>
git diff --cached --check
git diff --cached --stat
git diff --cached
git commit -m "feat(scope): describe the change"
```

### Push and open a pull request

```bash
git push -u origin feature/your-feature-name
```

Open a pull request into `main`, link the related issue, document the change, and include verification results.

### Commit convention

Use conventional, scoped commit messages:

```text
feat(search): support conversational refinement
fix(search): add timeout to decision client
test(search): cover conversational search flow
refactor(search): extract search execution
docs(readme): update project documentation
```

Common prefixes:

- `feat` — new user-facing or internal capability;
- `fix` — defect correction;
- `test` — test-only changes;
- `refactor` — structural change without intended behavior change;
- `docs` — documentation;
- `chore` — maintenance or tooling.
