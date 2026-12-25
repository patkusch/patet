# Changelog

## 0.2.1 (2026-12-25)

- `patet scan` passed when the build folder did not exist or held no HTML or JavaScript, so a typo in a build script looked like a clean result. It now says so and exits with 2.
- A storage bucket with a dash, dot or space in its name, such as `user-uploads`, was left out of the check without a word.
- When the address you gave redirects, for example from `myapp.example` to `www.myapp.example`, patet skipped the scripts because they were on "another site", and so found no tables. It now reads them from where the page ended up.
- `patet check myapp.example`, without `https://`, ended in a Python error. It now asks for the full address.
- A name in `--tables` that patet cannot ask for, such as `public.users`, was dropped without a word, so the table looked checked. It is now refused, with the reason.
- Giving a server key with `--key` by mistake was reported as "A server key is in your website's code", which was not true. patet now says it needs the browser key.

## 0.2.0 (2026-12-14)

- A storage answer that is not a list of files is now reported as an error. It used to be called closed, which patet could not know.
- The report names every table and bucket it could not check. Before, a failed check could still end with "Nothing open found."
- The report says when it could not read the project's sign-up settings.
- `--json` has a `not_checked` list with the same names.
- **Changed:** patet now exits with 2 when it could not check something, so an automated run cannot pass on a check that never happened. It used to exit with 0. Something open still exits with 1.

## 0.1.1 (2026-12-10)

- A live test runs patet in CI against real Postgres 17 and PostgREST v16.5 with seven planted tables. All seven are reported correctly.
- An open table whose code asks for every column (`select("*")`) now says to run with `--columns`, instead of looking harmless.

## 0.1.0 (2026-11-18)

First release.

- `patet check URL --i-own-this` reads your site's HTML and JavaScript, finds the Supabase project, the browser key and the tables your code uses, then counts what a stranger can read from each table without downloading rows.
- Open tables are graded by the personal data their column names suggest. `--columns` learns the names from one row and drops the values.
- Checks storage bucket listings and sign-up settings.
- Flags a service role or secret key in your site's code as critical.
- `patet scan FOLDER` does the key and table checks on a build folder, offline. A GitHub Action wraps it.
- `--fix` prints SQL to close each open table, for review.
