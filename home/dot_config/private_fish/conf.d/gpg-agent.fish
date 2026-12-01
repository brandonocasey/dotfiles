# Start gpg-agent when fish starts, so it usually runs outside agent sessions.
# One started inside a session carries its CLAUDE_PID, and `agt cleanup` stops
# it once it is a day old and that session has ended, which drops the cached
# passphrases.
type -q gpgconf
and gpgconf --launch gpg-agent
