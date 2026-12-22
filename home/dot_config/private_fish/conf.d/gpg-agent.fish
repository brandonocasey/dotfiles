# Start gpg-agent here, so agent sessions rarely start it and passphrases
# stay cached. Agent cleanup (`agt cleanup --only processes`) stops day-old
# tools of ended sessions.
# gpgconf --launch takes 0.5 s even when the agent runs, so check first.
if type -q gpgconf; and not pgrep -u (id -u) -x gpg-agent >/dev/null 2>&1
    gpgconf --launch gpg-agent
end
