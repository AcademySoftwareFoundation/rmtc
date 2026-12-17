// SPDX-License-Identifier: Apache-2.0
// Copyright Contributors to the RMTC Project

import { useMemo } from 'react'

import {
    DataGrid,
    type GridColDef,
} from '@mui/x-data-grid'
import Box from '@mui/material/Box'
import { Paper } from '@mui/material'

import { useQuery } from '@tanstack/react-query'

import type { Entity, Resource } from '../api/client.ts'
import { getResource, getDamicus } from '../api/client.ts'
import { DamicusIcons } from './Damicus.tsx'


function formatValue(value: unknown): string {
    if (value === null || value === undefined) return '-'
    if (Array.isArray(value)) return value.map(formatValue).join(', ')
    if (typeof value === 'object') {
        const obj = value as Record<string, unknown>
        if ('name' in obj) return String(obj.name)  // reference: {_id, _type_name, name}
        return JSON.stringify(obj)                  // nested member object (placeholder for now)
    }
    return String(value)
}

export function toLabel(key: string): string {
    return key
        .split('_')
        .filter(Boolean)
        .map((word) => word[0].toUpperCase() + word.slice(1))
        .join(' ')
}

const LEADING = ['name',]
const HIDDEN = ['_id', '_type_name', 'active', 'externals', 'instantiated_at', 'context', 'ancestors']
const COLUMN_OVERRIDES: Record<string, Partial<GridColDef>> = {
    damicus_string: {
        headerName: 'Da-M-I-C-Us',
        minWidth: 200,
        sortable: false,
        filterable: false,
        renderCell: (params) => <DamicusIcons damicusString={params.value} />,
    },
}

function columnsFor(rows: Entity[], pinned: string[]): GridColDef[] {
    const isFilled = (value: unknown) =>
        (value !== null && value !== undefined && value !== '')
        && !(Array.isArray(value) && value.length === 0)

    const filledProperties = new Map<string, number>()

    // Count which entity properties have values
    rows.forEach((row) => {
        Object.entries(row).forEach(([k, v]) => {
            const currentCount = filledProperties.get(k) ?? 0
            const increment = isFilled(v) ? 1 : 0
            filledProperties.set(k, currentCount + increment)
        })
    })

    // Sort properties by how many are filled
    const rest = [...filledProperties.keys()]
        .filter((k) => !LEADING.includes(k) && !HIDDEN.includes(k) && !pinned.includes(k))
        .sort((a, b) =>
            (filledProperties.get(b)! - filledProperties.get(a)!)
            || a.localeCompare(b),
        )

    // Format as a GridColDef[]
    return [...LEADING, ...pinned, ...rest].map((field) => ({
        field,
        headerName: toLabel(field),
        minWidth: 140,
        flex: 1,
        valueGetter: (value: unknown) =>
            value !== null && typeof value === 'object' ? formatValue(value) : value,
        ...COLUMN_OVERRIDES[field],
    }))
}

function addDamicusRows(
    rows: Entity[],
    damicusRecord: Record<string, string | null>,  // null: model has no weights
    fallback: string,
): Entity[] {
    return rows.map(row =>
        ({ ...row, damicus_string: damicusRecord[row._id] ?? fallback })
    )
}

function getModelIds(models: Entity[]): string[] {
    return models.map(model => model._id)
}

export default function DataTable({ name, resource }: { name: string, resource: Resource }) {
    const entityQueryResult = useQuery({
        queryKey: [resource, name],
        queryFn: () => getResource(name, resource, undefined, false),
        enabled: !!name,
    })

    // Get the model IDs to query for damicus rows
    const modelIds = useMemo(
        () => resource === 'models' ? getModelIds(entityQueryResult.data ?? []) : [],
        [resource, entityQueryResult.data]
    )

    const damicusQueryResult = useQuery({
        queryKey: ['damicus', modelIds],
        queryFn: () => getDamicus(modelIds),
        enabled: resource === 'models' && modelIds.length > 0,
    })

    const damicusFallback = damicusQueryResult.isPending ? '...' : '-'
    const rows = useMemo(
        () => resource === 'models'
            ? addDamicusRows(entityQueryResult.data ?? [], damicusQueryResult.data ?? {}, damicusFallback)
            : entityQueryResult.data ?? [],
        [resource, entityQueryResult.data, damicusQueryResult.data, damicusFallback]
    )

    // Construct columns
    const pinnedColumns = useMemo(() => resource === 'models' ? ['damicus_string'] : [], [resource])
    const columns = useMemo(() => columnsFor(rows, pinnedColumns), [rows, pinnedColumns])

    return (
        <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
            <Paper
                variant="outlined"
                sx={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column',
                      overflow: 'hidden' }}
            >
                <DataGrid
                    rows={rows}
                    getRowId={(row) => row._id}
                    // loading={entityQueryResult.isLoading}
                    columns={columns}
                    rowHeight={44}
                    sx={(theme) => ({
                        flex: 1,
                        minHeight: 0,
                        border: 0,
                        bgcolor: 'background.paper',
                        '--DataGrid-containerBackground': theme.palette.background.paper,
                        '--DataGrid-pinnedBackground': theme.palette.background.paper,
                        '& .MuiDataGrid-columnHeaderTitle': {
                            fontSize: 12,
                            fontWeight: 600,
                            textTransform: 'uppercase',
                            letterSpacing: '0.06em',
                            color: 'text.secondary',
                        },
                        [`& .MuiDataGrid-row--borderBottom .MuiDataGrid-columnHeader,
                        & .MuiDataGrid-row--borderBottom .MuiDataGrid-filler,
                        & .MuiDataGrid-row--borderBottom .MuiDataGrid-scrollbarFiller`]: {
                            borderBottomColor: theme.palette.grey[200],
                        },
                    })}
                />
            </Paper>
        </Box>
    )
}
