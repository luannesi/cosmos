@echo off
rem Invólucro para Windows: `episodic-ref` é Python com shebang, que o Windows não lê.
rem `-3` faz o launcher `py` ignorar o shebang do script.
py -3 "%~dp0episodic-ref" %*
