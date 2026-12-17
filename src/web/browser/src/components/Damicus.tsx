import { Fragment } from 'react'
import { Box, Tooltip, Typography } from '@mui/material'

const ICONS = import.meta.glob<string>(
    '../assets/damicus/*.png',
    { eager: true, import: 'default' }
)

// Map '../assets/damicus/*.png' -> 'WD'
export const DAMICUS_ICONS: Record<string, string> =
Object.fromEntries(
    Object.entries(ICONS).map(([path, url]) =>
[path.split('/').pop()!.replace('.png', ''), url]),
)
export type DamicusPart = { dimension: string, codes: string[] }

export function parseDamicus(s: string): DamicusPart[] {
    return s.split('-')
        .map(segment => segment.split(':'))
        .filter(pair => pair.length === 2)
        .map(([dimension, value]) => ({
            dimension,
            codes: value.split('+'),
        }))
}

const DIMENSIONS = ['Da', 'M', 'I', 'C', 'Us']
const SIZE = 28

function DamicusTile({ dimension, code }: { dimension: string, code: string }) {
    const url = DAMICUS_ICONS[code]
    return url ? (
        <img src={url} alt={code} width={SIZE} height={SIZE} />
    ) : (
        // '?' or a code with no icon
        <Box sx={{ // A dashed tile
            width: SIZE, height: SIZE, boxSizing: 'border-box', borderRadius: '6px',
            border: '2px dashed', borderColor: 'grey.500', color: 'grey.600',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: code === '?' ? 16 : 9, fontWeight: 700,
        }}>
            {code}
        </Box>
    )
}

export function DamicusIcons({ damicusString }: { damicusString: string }) {
    const parts = parseDamicus(damicusString)
    if (parts.length === 0) return <>{damicusString}</>

    const byDimension = Object.fromEntries(parts.map(p => [p.dimension, p.codes]))
    return (
        <Tooltip title={damicusString}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75, height: '100%' }}>
                {DIMENSIONS.map(dimension => (
                <Box key={dimension} sx={{ display: 'flex', alignItems: 'center', gap: 0.25 }}>
                    {(byDimension[dimension] ?? ['unset']).map((code, i) => (
                        <Fragment key={`${dimension}-${i}`}>
                            {i > 0 && (
                                <Typography
                                    component="span"
                                    sx={{ fontSize: 14, fontWeight: 700, color: 'text.secondary', lineHeight: 1 }}
                                >
                                    +
                                </Typography>
                            )}
                            <DamicusTile dimension={dimension} code={code} />
                        </Fragment>
                    ))}
                </Box>
            ))}
            </Box>
        </Tooltip>
    )
}
