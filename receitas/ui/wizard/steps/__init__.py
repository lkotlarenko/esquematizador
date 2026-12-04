"""The welcome guide's steps, one module each, in the order they are shown."""

from receitas.ui.wizard.steps import daily, done, folder, keys, name, welcome

BUILDERS = (
    welcome.build,
    name.build,
    lambda wizard: keys.build(wizard, 2),
    lambda wizard: keys.build(wizard, 3),
    folder.build,
    daily.build,
    done.build,
)
