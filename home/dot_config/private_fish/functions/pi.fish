# Pi bills the Anthropic API key; `command pi` runs plain Pi
function pi --description 'Pi on the Anthropic API key'
    claude-pi-api $argv
end
