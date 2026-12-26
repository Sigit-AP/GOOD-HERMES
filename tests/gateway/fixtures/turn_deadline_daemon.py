"""Run the real owner, holding only the deadline probe's row before execution."""

import runpy

from gateway.session_authority import SessionAuthority, admission_row


def main():
    schedule = SessionAuthority._schedule

    def hold_probe(self, ref):
        rows = self.persistence.admissions.list(session_id=ref.session_id)
        if any(admission_row(row)["payload"].get("text") == "DEADLINE_PROBE" for row in rows):
            return
        return schedule(self, ref)

    SessionAuthority._schedule = hold_probe
    runpy.run_module("gateway.run", run_name="__main__")


if __name__ == "__main__":
    main()
