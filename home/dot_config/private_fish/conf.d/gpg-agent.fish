# Start gpg-agent here, so agent sessions rarely start it and passphrases
# stay cached. Agent cleanup (`agt cleanup --only processes`) stops day-old
# tools of ended sessions.
type -q gpgconf
and gpgconf --launch gpg-agent
