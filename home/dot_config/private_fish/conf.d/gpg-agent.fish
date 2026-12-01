# Start gpg-agent from the login shell, so it never carries an agent session's
# CLAUDE_PID: `agt cleanup` stops such processes a day after their session
# ends, which drops the cached passphrases. Does nothing while an agent runs.
type -q gpgconf
and gpgconf --launch gpg-agent
