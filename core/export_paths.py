"""Shared export destinations and protection of the loaded source."""
import os
import shutil
import tempfile
from pathlib import Path


def export_paths(output_path, include_settings=True, *, layers_format=None, linear=False, prominences=False):
    output = Path(output_path)
    paths = [output, output.with_name(output.stem + '_preview.jpg')]
    if include_settings:
        paths.append(output.with_suffix('.json'))
    if layers_format is not None:
        paths.append(output.with_name(output.stem+'_PS_layers'+('.psb' if layers_format=='psb' else '')))
    if linear:
        paths.append(output.with_name(output.stem+'_sources'))
    if prominences:
        paths.append(output.with_name(output.stem+'_prominences'))
    return paths


def available_export_path(output_path, **products):
    """Choose one unused stem for every companion in a layered export."""
    output=Path(output_path)
    candidate=output
    suffix=2
    while any(path.exists() or path.is_symlink() for path in export_paths(candidate,**products)):
        candidate=output.with_name(output.stem+f'_{suffix}'+output.suffix)
        suffix+=1
    return candidate


def protect_source(destinations, source_path):
    if not source_path:
        return
    source = Path(source_path)
    for destination in map(Path, destinations):
        if (destination.resolve() == source.resolve()
                or (destination.exists() and source.exists() and destination.samefile(source))):
            raise ValueError(f'Export destination would overwrite the original image: {destination}')


def publish_export(staged, destinations, source_path, *, replace_existing):
    """Publish a staged bundle and undo completed moves on ordinary I/O failures."""
    lock = destinations[0].with_name('.' + destinations[0].stem + '.eclipse-publish')
    with lock.open('xb'):
        pass
    try:
        _publish_locked(staged, destinations, source_path, replace_existing)
    finally:
        lock.unlink(missing_ok=True)


def _publish_locked(staged, destinations, source_path, replace_existing):
    protect_source(destinations, source_path)
    for destination in destinations:
        if destination.exists() or destination.is_symlink():
            if not replace_existing:
                raise FileExistsError(destination)
            if destination.is_dir():
                raise IsADirectoryError(destination)

    backup_dir = None
    published = []
    keep_backups = False
    try:
        for temporary, destination in zip(staged, destinations):
            protect_source([destination], source_path)
            backup = None
            if destination.exists() or destination.is_symlink():
                if not replace_existing:
                    raise FileExistsError(destination)
                if backup_dir is None:
                    backup_dir = Path(tempfile.mkdtemp(prefix='.eclipse-recovery-', dir=destination.parent))
                backup = backup_dir / destination.name
                shutil.copy2(destination, backup, follow_symlinks=False)
            os.replace(temporary, destination)
            published.append((destination, backup))
    except (OSError, ValueError) as error:
        failed = []
        for destination, backup in reversed(published):
            try:
                if backup is not None:
                    os.replace(backup, destination)
                elif destination.is_dir():
                    shutil.rmtree(destination)
                else:
                    destination.unlink()
            except OSError:
                failed.append(str(destination))
        if failed:
            keep_backups = True
            recovery = f'; recovery copies in {backup_dir}' if backup_dir is not None else ''
            raise OSError(f'{error}; could not roll back {", ".join(failed)}{recovery}') from error
        raise
    finally:
        if backup_dir is not None and not keep_backups:
            shutil.rmtree(backup_dir)
